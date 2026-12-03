from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import select

from app.errors import ExtractionFailedError, FullTextUnavailableError, IngestionPendingError
from app.intelligence.evidence import EvidenceVerifier
from app.intelligence.retrieval import RetrievedChunk, retrieve_chunks
from app.llm.prompts import (
    METHODOLOGY_FIELDS,
    RESULTS_FIELDS,
    SUMMARY_FIELDS,
    SUPPORT_PROMPT_VERSION,
    prompt_version,
    system_prompt,
    user_payload,
)
from app.models.db import Extraction, Paper
from app.models.schemas import (
    ExtractedField,
    MethodologyData,
    ResultsData,
    SummaryData,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper

SummaryMode = Literal["skim", "understand", "reproduce"]
EXTRACTION_TEMPERATURE = 0.0

SUMMARY_QUERIES: dict[str, tuple[str, tuple[str, ...] | None]] = {
    "problem": ("research problem motivation challenge addressed", ("abstract", "introduction")),
    "method": ("proposed method approach architecture model", ("method", "abstract")),
    # `other` is a fallback for body text that section detection could not map.
    "dataset": (
        "dataset corpus benchmark training data",
        ("experiments", "results", "method", "other"),
    ),
    "metrics": (
        "evaluation metric BLEU accuracy F1 precision recall",
        ("results", "experiments", "other"),
    ),
    "results": (
        "reported results performance improvement comparison",
        ("results", "experiments", "other"),
    ),
    "limitations": (
        "limitations future work open problems",
        ("limitations", "discussion", "conclusion", "future_work"),
    ),
}

METHODOLOGY_QUERIES = (
    ("algorithm approach proposed model", None),
    ("architecture layers encoder decoder network", ("method",)),
    ("hyperparameters learning rate batch size epochs dropout", ("method", "experiments")),
    ("training setup optimizer GPU steps fine-tuning", ("experiments", "method")),
)

RESULTS_QUERIES = (
    ("dataset benchmark corpus used for evaluation", ("experiments", "results")),
    ("metric BLEU accuracy F1 precision recall mAP", ("results", "experiments")),
    ("reported result value performance score", ("results",)),
    ("baseline comparison state of the art previous methods", ("results", "experiments")),
)


@dataclass
class ExtractionOutcome:
    data: Any
    warnings: list[WarningMessage] = field(default_factory=list)
    dropped: int = 0
    abstract_only: bool = False
    raw_fields: list[dict[str, Any]] = field(default_factory=list)


async def summarize_paper(
    context: ServiceContext, paper_id: str, *, mode: SummaryMode = "skim"
) -> ExtractionOutcome:
    paper = await get_paper(context.session, paper_id, user=context.user)
    return await _run_extraction(
        context,
        paper,
        kind="summary",
        task="summary",
        mode=mode,
        queries=SUMMARY_QUERIES,
        expected_fields=SUMMARY_FIELDS,
        single_value=True,
    )


async def extract_methodology(context: ServiceContext, paper_id: str) -> ExtractionOutcome:
    paper = await get_paper(context.session, paper_id, user=context.user)
    return await _run_extraction(
        context,
        paper,
        kind="methodology",
        task="methodology",
        mode=None,
        queries={
            name: (query, sections)
            for (query, sections), name in zip(METHODOLOGY_QUERIES, METHODOLOGY_FIELDS, strict=True)
        },
        expected_fields=METHODOLOGY_FIELDS,
        single_value=False,
    )


async def extract_results(context: ServiceContext, paper_id: str) -> ExtractionOutcome:
    paper = await get_paper(context.session, paper_id, user=context.user)
    return await _run_extraction(
        context,
        paper,
        kind="results",
        task="results",
        mode=None,
        queries={
            name: (query, sections)
            for (query, sections), name in zip(RESULTS_QUERIES, RESULTS_FIELDS, strict=True)
        },
        expected_fields=RESULTS_FIELDS,
        single_value=False,
    )


async def _run_extraction(
    context: ServiceContext,
    paper: Paper,
    *,
    kind: str,
    task: str,
    mode: str | None,
    queries: dict[str, tuple[str, tuple[str, ...] | None]],
    expected_fields: tuple[str, ...],
    single_value: bool,
) -> ExtractionOutcome:
    version = prompt_version(task, mode)
    cached = await context.session.scalar(
        select(Extraction).where(
            Extraction.paper_id == paper.id,
            Extraction.kind == kind,
            Extraction.prompt_version == version,
            Extraction.support_prompt_version == SUPPORT_PROMPT_VERSION,
            Extraction.model == context.llm.model_name,
        )
    )
    if cached is not None:
        fields = [ExtractedField.model_validate(item) for item in cached.content.get("fields", [])]
        dropped = int(cached.content.get("verification_dropped", 0))
        warnings = _warnings_for(paper, dropped, cached.content)
        return ExtractionOutcome(
            data=_data_for(kind, paper, mode, fields),
            warnings=warnings,
            dropped=dropped,
            abstract_only=paper.access_status == "abstract_only",
            raw_fields=list(cached.content.get("raw_fields") or []),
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

    passages = await _collect_passages(context, paper.id, queries)
    if not passages:
        fields = [
            ExtractedField(name=name, status="not_reported", value=None, evidence=[])
            for name in expected_fields
        ]
        content = {
            "fields": [item.model_dump(mode="json") for item in fields],
            "raw_fields": [],
            "verification_dropped": 0,
            "verification_prompt_version": SUPPORT_PROMPT_VERSION,
            "no_passages": True,
        }
        await _save_extraction(context, paper.id, kind, version, content)
        return ExtractionOutcome(
            data=_data_for(kind, paper, mode, fields),
            warnings=outcome.warnings
            + [
                WarningMessage(
                    code="NO_PASSAGES",
                    message="No indexed passages were found for this extraction.",
                )
            ],
            abstract_only=paper.access_status == "abstract_only",
            raw_fields=[],
        )

    raw_fields = await _generate_fields(context, task, mode, passages)
    ordered = _normalise_fields(raw_fields, expected_fields, single_value=single_value)
    verifier = EvidenceVerifier(context.session, paper.id, context.llm)
    verification = await verifier.verify_fields(ordered)
    fields = _ensure_expected(verification.fields, expected_fields, single_value)
    content = {
        "fields": [item.model_dump(mode="json") for item in fields],
        "raw_fields": ordered,
        "verification_dropped": verification.dropped,
        "verification_prompt_version": SUPPORT_PROMPT_VERSION,
    }
    await _save_extraction(context, paper.id, kind, version, content)
    warnings = outcome.warnings + verification.warnings
    warnings.extend(_warnings_for(paper, verification.dropped, content))
    return ExtractionOutcome(
        data=_data_for(kind, paper, mode, fields),
        warnings=_dedupe_warnings(warnings),
        dropped=verification.dropped,
        abstract_only=paper.access_status == "abstract_only",
        raw_fields=ordered,
    )


async def _collect_passages(
    context: ServiceContext,
    paper_id: uuid.UUID,
    queries: dict[str, tuple[str, tuple[str, ...] | None]],
) -> list[dict[str, Any]]:
    seen: set[uuid.UUID] = set()
    retrieved: list[RetrievedChunk] = []
    per_query: list[list[RetrievedChunk]] = []
    for query, sections in queries.values():
        per_query.append(
            await retrieve_chunks(
                context.session,
                context.embeddings,
                query,
                paper_ids=[paper_id],
                sections=list(sections) if sections else None,
                limit=2,
            )
        )

    # Give every query one slot before filling the remaining budget with
    # second choices. Otherwise early queries can consume the whole cap and
    # starve later fields such as limitations.
    for chunks in per_query:
        for item in chunks:
            if item.chunk.id in seen:
                continue
            seen.add(item.chunk.id)
            retrieved.append(item)
            break

    for chunks in per_query:
        for item in chunks:
            if item.chunk.id in seen:
                continue
            seen.add(item.chunk.id)
            retrieved.append(item)
            if len(retrieved) >= 10:
                break
        if len(retrieved) >= 10:
            break

    return [
        {
            "chunk_id": str(item.chunk.id),
            "section": item.section_name,
            "page": item.chunk.page_start,
            "text": item.chunk.text[:2000],
        }
        for item in retrieved[:10]
    ]


async def _generate_fields(
    context: ServiceContext,
    task: str,
    mode: str | None,
    passages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    system = system_prompt(task, mode)
    user = user_payload(task, passages, mode=mode)
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw = await context.llm.generate_json(
                system=system,
                user=user,
                task=task,
                temperature=EXTRACTION_TEMPERATURE,
            )
            fields = raw.get("fields")
            if not isinstance(fields, list) or not all(isinstance(item, dict) for item in fields):
                raise ValueError("LLM response must contain a fields list")
            return fields
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON object "
                    f"matching the schema. Error: {exc}"
                )
    raise ExtractionFailedError(f"Extraction failed after one retry: {last_error}")


def _normalise_fields(
    raw_fields: list[dict[str, Any]],
    expected_fields: tuple[str, ...],
    *,
    single_value: bool,
) -> list[dict[str, Any]]:
    allowed = set(expected_fields)
    filtered = [item for item in raw_fields if item.get("name") in allowed]
    if single_value:
        by_name: dict[str, dict[str, Any]] = {}
        for item in filtered:
            by_name.setdefault(str(item.get("name")), item)
        return [by_name[name] for name in expected_fields if name in by_name]
    return filtered


def _ensure_expected(
    fields: list[ExtractedField],
    expected_fields: tuple[str, ...],
    single_value: bool,
) -> list[ExtractedField]:
    present = {field.name for field in fields}
    if single_value:
        by_name = {field.name: field for field in fields}
        return [
            by_name.get(name)
            or ExtractedField(name=name, status="not_reported", value=None, evidence=[])
            for name in expected_fields
        ]
    for name in expected_fields:
        if name not in present:
            fields.append(ExtractedField(name=name, status="not_reported", value=None, evidence=[]))
    return fields


def _data_for(kind: str, paper: Paper, mode: str | None, fields: list[ExtractedField]):
    if kind == "summary":
        return SummaryData(
            paper_id=str(paper.id),
            mode=mode or "skim",
            fields=fields,
        )
    if kind == "methodology":
        return MethodologyData(paper_id=str(paper.id), fields=fields)
    return ResultsData(paper_id=str(paper.id), fields=fields)


def _warnings_for(paper: Paper, dropped: int, content: dict[str, Any]) -> list[WarningMessage]:
    warnings: list[WarningMessage] = []
    if paper.access_status == "abstract_only":
        warnings.append(
            WarningMessage(
                code="ABSTRACT_ONLY",
                message="Only the abstract is indexed; this result is limited to abstract text.",
            )
        )
    if dropped:
        warnings.append(
            WarningMessage(
                code="PARTIAL_EXTRACTION",
                message=f"The evidence verifier dropped {dropped} item(s).",
            )
        )
    if content.get("no_passages"):
        warnings.append(
            WarningMessage(
                code="NO_PASSAGES",
                message="No indexed passages were found for this extraction.",
            )
        )
    return warnings


def _dedupe_warnings(warnings: list[WarningMessage]) -> list[WarningMessage]:
    result: list[WarningMessage] = []
    seen: set[tuple[str, str]] = set()
    for warning in warnings:
        key = (warning.code, warning.message)
        if key not in seen:
            seen.add(key)
            result.append(warning)
    return result


async def _save_extraction(
    context: ServiceContext,
    paper_id: uuid.UUID,
    kind: str,
    version: str,
    content: dict[str, Any],
) -> None:
    context.session.add(
        Extraction(
            paper_id=paper_id,
            kind=kind,
            content=content,
            model=context.llm.model_name,
            prompt_version=version,
            support_prompt_version=SUPPORT_PROMPT_VERSION,
            temperature=EXTRACTION_TEMPERATURE,
        )
    )
    await context.session.commit()
