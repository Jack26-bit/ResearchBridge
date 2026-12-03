from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.errors import ExtractionFailedError, FullTextUnavailableError, IngestionPendingError
from app.intelligence.evidence import EvidenceVerifier
from app.intelligence.extraction import (
    EXTRACTION_TEMPERATURE,
    ExtractionOutcome,
    _collect_passages,
    _dedupe_warnings,
    _save_extraction,
    _warnings_for,
)
from app.llm.prompts import SUPPORT_PROMPT_VERSION, prompt_version, system_prompt, user_payload
from app.models.db import Extraction, Paper
from app.models.schemas import (
    Confidence,
    FutureScopeData,
    FutureScopeItem,
    FutureScopeType,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper

SCOPE_QUERY = "future work next steps limitations open problems challenges"
ALL_SECTIONS = ("future_work", "limitations", "discussion", "conclusion")
TYPE_ALIASES = {
    "explicit_future_work": "explicit_future_work",
    "explicit_future_works": "explicit_future_work",
    "future_work": "explicit_future_work",
    "future_works": "explicit_future_work",
    "future": "explicit_future_work",
    "explicit": "explicit_future_work",
    "limitation": "limitation",
    "limitations": "limitation",
    "open_problem": "open_problem",
    "open_problems": "open_problem",
    "problem": "open_problem",
    "problems": "open_problem",
}


def _scope_mode(include_limitations: bool) -> str:
    return "include_limitations" if include_limitations else "explicit_only"


def _normalise_type(value: Any) -> FutureScopeType | None:
    key = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    result = TYPE_ALIASES.get(key)
    if result == "explicit_future_work":
        return "explicit_future_work"
    if result == "limitation":
        return "limitation"
    if result == "open_problem":
        return "open_problem"
    return None


def _scope_confidence(item_type: FutureScopeType, value: Any) -> Confidence:
    requested = value if value in {"high", "medium", "low"} else "medium"
    if item_type == "explicit_future_work":
        return "high"
    # Limitation-derived items are never high confidence.
    return "medium" if requested == "high" else requested


def _empty_warning(include_limitations: bool) -> WarningMessage:
    if include_limitations:
        message = "No future work, limitations or open problems were found in the indexed text."
    else:
        message = "No explicit future-work statements were found in the indexed text."
    return WarningMessage(code="NO_FUTURE_SCOPE", message=message)


def _scope_warnings(
    paper: Paper,
    dropped: int,
    content: dict[str, Any],
    include_limitations: bool,
) -> list[WarningMessage]:
    warnings = _warnings_for(paper, dropped, content)
    if not content.get("items"):
        warnings.append(_empty_warning(include_limitations))
    return _dedupe_warnings(warnings)


def _normalise_items(
    raw_items: list[dict[str, Any]],
    *,
    include_limitations: bool,
) -> tuple[list[dict[str, Any]], int, list[WarningMessage]]:
    normalised: list[dict[str, Any]] = []
    dropped = 0
    warnings: list[WarningMessage] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="EVIDENCE_DROPPED",
                    message="Dropped future-scope item: item is not an object.",
                )
            )
            continue
        item_type = _normalise_type(raw.get("type"))
        if item_type is None:
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="EVIDENCE_DROPPED",
                    message=(
                        "Dropped future-scope item: type must be explicit_future_work, "
                        "limitation or open_problem."
                    ),
                )
            )
            continue
        if not include_limitations and item_type != "explicit_future_work":
            # The caller asked for explicit future work only; this is a filter,
            # not a failed item.
            continue
        evidence = raw.get("evidence")
        if isinstance(evidence, dict):
            evidence = [evidence]
        if not isinstance(evidence, list) or not evidence:
            # The future_scope prompt uses flat chunk_id/excerpt fields; accept
            # them as a single evidence item so both shapes verify the same way.
            if raw.get("chunk_id") or raw.get("excerpt"):
                evidence = [
                    {
                        "chunk_id": raw.get("chunk_id"),
                        "excerpt": raw.get("excerpt"),
                        "confidence": raw.get("confidence"),
                    }
                ]
            else:
                evidence = []
        normalised.append({**raw, "type": item_type, "evidence": evidence})
    return normalised, dropped, warnings


async def _generate_items(
    context: ServiceContext,
    *,
    mode: str,
    passages: list[dict[str, Any]],
    include_limitations: bool,
) -> list[dict[str, Any]]:
    system = system_prompt("future_scope", mode)
    user = user_payload(
        "future_scope",
        passages,
        mode=mode,
        include_limitations=include_limitations,
    )
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw = await context.llm.generate_json(
                system=system,
                user=user,
                task="future_scope",
                temperature=EXTRACTION_TEMPERATURE,
            )
            items = raw.get("items")
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ValueError("LLM response must contain an items list")
            return items
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON "
                    "object matching the schema. "
                    f"Error: {exc}"
                )
    raise ExtractionFailedError(f"Future-scope extraction failed after one retry: {last_error}")


async def extract_future_scope(
    context: ServiceContext,
    paper_id: str,
    *,
    include_limitations: bool = True,
) -> ExtractionOutcome:
    paper = await get_paper(context.session, paper_id, user=context.user)
    mode = _scope_mode(include_limitations)
    version = prompt_version("future_scope", mode)
    cached = await context.session.scalar(
        select(Extraction).where(
            Extraction.paper_id == paper.id,
            Extraction.kind == "future_scope",
            Extraction.prompt_version == version,
            Extraction.support_prompt_version == SUPPORT_PROMPT_VERSION,
            Extraction.model == context.llm.model_name,
        )
    )
    if cached is not None:
        items = [FutureScopeItem.model_validate(item) for item in cached.content.get("items", [])]
        dropped = int(cached.content.get("verification_dropped", 0))
        return ExtractionOutcome(
            data=FutureScopeData(
                paper_id=str(paper.id),
                include_limitations=include_limitations,
                items=items,
            ),
            warnings=_scope_warnings(paper, dropped, cached.content, include_limitations),
            dropped=dropped,
            abstract_only=paper.access_status == "abstract_only",
            raw_fields=list(cached.content.get("raw_items") or []),
        )

    outcome = await ensure_ingested(context, paper)
    if outcome.status == "pending":
        job_id = str(outcome.job.id) if outcome.job else ""
        raise IngestionPendingError(
            paper_id=str(paper.id),
            job_id=job_id,
            retry_after_seconds=context.settings.retry_after_seconds,
        )
    if outcome.status == "failed":
        error = outcome.job.error if outcome.job and outcome.job.error else "Ingestion failed"
        raise FullTextUnavailableError(error)

    sections = ALL_SECTIONS
    passages = await _collect_passages(
        context,
        paper.id,
        {"future_scope": (SCOPE_QUERY, sections)},
    )
    if not passages:
        content = {
            "items": [],
            "raw_items": [],
            "verification_dropped": 0,
            "verification_prompt_version": SUPPORT_PROMPT_VERSION,
            "no_items": True,
            "no_passages": True,
            "include_limitations": include_limitations,
        }
        await _save_extraction(context, paper.id, "future_scope", version, content)
        return ExtractionOutcome(
            data=FutureScopeData(
                paper_id=str(paper.id),
                include_limitations=include_limitations,
                items=[],
            ),
            warnings=_dedupe_warnings(
                outcome.warnings + _scope_warnings(paper, 0, content, include_limitations)
            ),
            abstract_only=paper.access_status == "abstract_only",
            raw_fields=[],
        )

    raw_items = await _generate_items(
        context,
        mode=mode,
        passages=passages,
        include_limitations=include_limitations,
    )
    normalised, type_dropped, type_warnings = _normalise_items(
        raw_items,
        include_limitations=include_limitations,
    )
    verifier = EvidenceVerifier(context.session, paper.id, context.llm)
    verification = await verifier.verify_items(
        normalised,
        label="future-scope item",
    )

    items: list[FutureScopeItem] = []
    seen: set[str] = set()
    for verified in verification.items:
        raw = verified.raw
        text = str(raw.get("text") or raw.get("value") or "").strip()
        item_type = _normalise_type(raw.get("type"))
        if item_type is None or not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        items.append(
            FutureScopeItem(
                text=text,
                type=item_type,
                evidence=verified.evidence,
                confidence=_scope_confidence(item_type, raw.get("confidence")),
            )
        )

    dropped = type_dropped + verification.dropped
    content = {
        "items": [item.model_dump(mode="json") for item in items],
        "raw_items": raw_items,
        "verification_dropped": dropped,
        "verification_prompt_version": SUPPORT_PROMPT_VERSION,
        "no_items": not items,
        "include_limitations": include_limitations,
    }
    await _save_extraction(context, paper.id, "future_scope", version, content)
    warnings = (
        outcome.warnings
        + type_warnings
        + verification.warnings
        + _scope_warnings(paper, dropped, content, include_limitations)
    )
    return ExtractionOutcome(
        data=FutureScopeData(
            paper_id=str(paper.id),
            include_limitations=include_limitations,
            items=items,
        ),
        warnings=_dedupe_warnings(warnings),
        dropped=dropped,
        abstract_only=paper.access_status == "abstract_only",
        raw_fields=raw_items,
    )
