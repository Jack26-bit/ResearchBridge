from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.errors import (
    ExtractionFailedError,
    FullTextUnavailableError,
    IngestionPendingError,
    InvalidInputError,
)
from app.intelligence.evidence import EvidenceVerifier
from app.intelligence.retrieval import retrieve_chunks
from app.llm.prompts import system_prompt, user_payload
from app.models.schemas import AnswerData, WarningMessage
from app.processing.sections import SECTION_TAXONOMY
from app.services.context import ServiceContext
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper


@dataclass
class AnswerOutcome:
    data: AnswerData
    warnings: list[WarningMessage] = field(default_factory=list)
    dropped: int = 0
    abstract_only: bool = False


async def ask_paper(
    context: ServiceContext,
    paper_id: str,
    *,
    question: str,
    sections: list[str] | None = None,
) -> AnswerOutcome:
    question = question.strip()
    if not question:
        raise InvalidInputError("question must not be empty")
    if sections:
        unknown = [section for section in sections if section not in SECTION_TAXONOMY]
        if unknown:
            raise InvalidInputError(f"Unknown sections: {', '.join(unknown)}")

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

    retrieved = await retrieve_chunks(
        context.session,
        context.embeddings,
        question,
        paper_ids=[paper.id],
        sections=sections,
        limit=5,
    )
    warnings = list(outcome.warnings)
    if not retrieved:
        return AnswerOutcome(
            data=AnswerData(
                paper_id=str(paper.id),
                question=question,
                status="not_reported",
                value=None,
                evidence=[],
            ),
            warnings=warnings
            + [
                WarningMessage(
                    code="NO_PASSAGES",
                    message="No indexed passages matched the question.",
                )
            ],
            abstract_only=paper.access_status == "abstract_only",
        )

    passages = [
        {
            "chunk_id": str(item.chunk.id),
            "section": item.section_name,
            "page": item.chunk.page_start,
            "text": item.chunk.text[:2000],
        }
        for item in retrieved
    ]
    system = system_prompt("ask")
    user = user_payload("ask", passages, question=question)
    last_error: Exception | None = None
    raw: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            candidate = await context.llm.generate_json(system=system, user=user, task="ask")
            if candidate.get("status") not in {"found", "not_reported"}:
                raise ValueError("answer status must be found or not_reported")
            if not isinstance(candidate.get("evidence", []), list):
                raise ValueError("answer evidence must be a list")
            raw = candidate
            break
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON object "
                    f"matching the schema. Error: {exc}"
                )
    if raw is None:
        raise ExtractionFailedError(f"Q&A extraction failed after one retry: {last_error}")

    verifier = EvidenceVerifier(context.session, paper.id, context.llm)
    verification = await verifier.verify_answer(raw, paper_id=paper.id, question=question)
    warnings.extend(verification.warnings)
    if paper.access_status == "abstract_only":
        warnings.append(
            WarningMessage(
                code="ABSTRACT_ONLY",
                message="Only the abstract is indexed; the answer is limited to abstract text.",
            )
        )
    return AnswerOutcome(
        data=verification.answer,
        warnings=_dedupe(warnings),
        dropped=verification.dropped,
        abstract_only=paper.access_status == "abstract_only",
    )


def _dedupe(warnings: list[WarningMessage]) -> list[WarningMessage]:
    result: list[WarningMessage] = []
    seen: set[tuple[str, str]] = set()
    for warning in warnings:
        key = (warning.code, warning.message)
        if key not in seen:
            seen.add(key)
            result.append(warning)
    return result
