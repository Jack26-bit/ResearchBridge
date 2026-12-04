from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from app.errors import (
    ExtractionFailedError,
    FullTextUnavailableError,
    IngestionPendingError,
    InvalidInputError,
)
from app.intelligence.evidence import EvidenceVerifier
from app.intelligence.retrieval import RetrievedChunk, retrieve_chunks
from app.llm.prompts import system_prompt, user_payload
from app.models.db import Chunk, Section
from app.models.schemas import (
    EquationExplanation,
    EquationSymbol,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper

EQUATION_TEMPERATURE = 0.0


@dataclass
class EquationOutcome:
    data: EquationExplanation
    warnings: list[WarningMessage] = field(default_factory=list)
    dropped: int = 0


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _dedupe_warnings(warnings: list[WarningMessage]) -> list[WarningMessage]:
    result: list[WarningMessage] = []
    seen: set[tuple[str, str]] = set()
    for warning in warnings:
        key = (warning.code, warning.message)
        if key in seen:
            continue
        seen.add(key)
        result.append(warning)
    return result


def _passages(
    retrieved: list[RetrievedChunk],
    exact: list[tuple[Chunk, str]],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for chunk, section_name in exact:
        key = str(chunk.id)
        if key in seen:
            continue
        seen.add(key)
        result.append(
            {
                "chunk_id": key,
                "section": section_name,
                "page": chunk.page_start,
                "text": chunk.text[:2000],
            }
        )
    for item in retrieved:
        key = str(item.chunk.id)
        if key in seen:
            continue
        seen.add(key)
        result.append(
            {
                "chunk_id": key,
                "section": item.section_name,
                "page": item.chunk.page_start,
                "text": item.chunk.text[:2000],
            }
        )
    return result[:8]


async def explain_equation(
    context: ServiceContext,
    paper_id: str,
    *,
    equation: str,
) -> EquationOutcome:
    equation = equation.strip()
    if not equation:
        raise InvalidInputError("equation must not be empty")

    paper = await get_paper(context.session, paper_id, user=context.user)
    outcome = await ensure_ingested(context, paper)
    if outcome.status == "pending":
        raise IngestionPendingError(
            paper_id=str(paper.id),
            job_id=str(outcome.job.id) if outcome.job else "",
            retry_after_seconds=context.settings.retry_after_seconds,
        )
    if outcome.status == "failed":
        raise FullTextUnavailableError(
            outcome.job.error if outcome.job and outcome.job.error else "Ingestion failed"
        )

    warnings = list(outcome.warnings)
    retrieved = await retrieve_chunks(
        context.session,
        context.embeddings,
        equation,
        paper_ids=[paper.id],
        limit=6,
    )
    wanted = _normalise(equation)
    rows = (
        await context.session.execute(
            select(Chunk, Section.name)
            .join(Section, Chunk.section_id == Section.id)
            .where(Chunk.paper_id == paper.id)
        )
    ).all()
    exact = [
        (chunk, section_name)
        for chunk, section_name in rows
        if wanted and wanted in _normalise(chunk.text)
    ]
    passages = _passages(retrieved, exact)
    if not passages:
        return EquationOutcome(
            data=EquationExplanation(
                paper_id=str(paper.id),
                equation=equation,
                status="not_reported",
                explanation=None,
                symbols=[],
                evidence=[],
            ),
            warnings=warnings
            + [
                WarningMessage(
                    code="NO_PASSAGES",
                    message="No indexed passages were available for this equation.",
                )
            ],
        )

    system = system_prompt("explain_equation")
    user = user_payload("explain_equation", passages, equation=equation)
    last_error: Exception | None = None
    raw: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            candidate = await context.llm.generate_json(
                system=system,
                user=user,
                task="explain_equation",
                temperature=EQUATION_TEMPERATURE,
            )
            if candidate.get("status") not in {"found", "not_reported"}:
                raise ValueError("status must be found or not_reported")
            if not isinstance(candidate.get("evidence", []), list):
                raise ValueError("evidence must be a list")
            if not isinstance(candidate.get("symbols", []), list):
                raise ValueError("symbols must be a list")
            raw = candidate
            break
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON "
                    f"object matching the schema. Error: {exc}"
                )
    if raw is None:
        raise ExtractionFailedError(f"Equation explanation failed after one retry: {last_error}")

    verifier = EvidenceVerifier(context.session, paper.id, context.llm)
    if raw.get("status") != "found" or not raw.get("explanation"):
        return EquationOutcome(
            data=EquationExplanation(
                paper_id=str(paper.id),
                equation=equation,
                status="not_reported",
                explanation=None,
                symbols=[],
                evidence=[],
            ),
            warnings=_dedupe_warnings(
                warnings
                + [
                    WarningMessage(
                        code="EQUATION_NOT_FOUND",
                        message="The paper does not explain the requested equation.",
                    )
                ]
            ),
        )

    explanation = str(raw["explanation"]).strip()
    evidence = await verifier.verify_evidence(raw.get("evidence") or [])
    if not evidence:
        return EquationOutcome(
            data=EquationExplanation(
                paper_id=str(paper.id),
                equation=equation,
                status="not_reported",
                explanation=None,
                symbols=[],
                evidence=[],
            ),
            warnings=_dedupe_warnings(
                warnings
                + [
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=(
                            "The equation explanation was dropped because no excerpt was verified."
                        ),
                    )
                ]
            ),
            dropped=1,
        )
    if not await verifier.verify_claim(
        name="equation_explanation",
        value=explanation,
        evidence=evidence,
    ):
        return EquationOutcome(
            data=EquationExplanation(
                paper_id=str(paper.id),
                equation=equation,
                status="not_reported",
                explanation=None,
                symbols=[],
                evidence=[],
            ),
            warnings=_dedupe_warnings(
                warnings
                + [
                    WarningMessage(
                        code="EVIDENCE_UNSUPPORTED",
                        message=(
                            "The equation explanation was dropped because its excerpts do "
                            "not directly support it."
                        ),
                    )
                ]
            ),
            dropped=1,
        )

    symbols: list[EquationSymbol] = []
    dropped = 0
    for raw_symbol in raw.get("symbols") or []:
        if not isinstance(raw_symbol, dict):
            continue
        symbol = str(raw_symbol.get("symbol") or "").strip()
        meaning = str(raw_symbol.get("meaning") or "").strip()
        if not symbol:
            continue
        defined = bool(raw_symbol.get("defined_in_paper", True))
        symbol_evidence = await verifier.verify_evidence(raw_symbol.get("evidence") or [])
        if defined and not symbol_evidence:
            defined = False
            meaning = "undefined in the paper"
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="SYMBOL_EVIDENCE_DROPPED",
                    message=(
                        f"Symbol {symbol!r} had no verified definition excerpt; marked undefined."
                    ),
                )
            )
        if not defined:
            symbol_evidence = []
            meaning = meaning or "undefined in the paper"
        if not meaning:
            continue
        symbols.append(
            EquationSymbol(
                symbol=symbol,
                meaning=meaning,
                defined_in_paper=defined,
                evidence=symbol_evidence,
            )
        )

    if not symbols:
        warnings.append(
            WarningMessage(
                code="NO_SYMBOLS",
                message="The paper did not define the symbols in the indexed passages.",
            )
        )

    return EquationOutcome(
        data=EquationExplanation(
            paper_id=str(paper.id),
            equation=equation,
            status="found",
            explanation=explanation,
            symbols=symbols,
            evidence=evidence,
        ),
        warnings=_dedupe_warnings(warnings),
        dropped=dropped,
    )
