from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.errors import IngestionPendingError, InvalidInputError
from app.intelligence.extraction import (
    ExtractionOutcome,
    extract_methodology,
    extract_results,
    summarize_paper,
)
from app.models.db import Paper
from app.models.schemas import (
    CompareCell,
    CompareMatrix,
    Evidence,
    ExtractedField,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper

DEFAULT_ASPECTS = ("architecture", "dataset", "metrics", "results", "limitations")
ALLOWED_ASPECTS = set(DEFAULT_ASPECTS)


@dataclass
class CompareOutcome:
    data: CompareMatrix
    papers: list[Paper] = field(default_factory=list)
    warnings: list[WarningMessage] = field(default_factory=list)
    pending: list[dict[str, str | int]] = field(default_factory=list)
    dropped: int = 0


@dataclass
class _PaperData:
    paper: Paper
    summary: ExtractionOutcome | None = None
    methodology: ExtractionOutcome | None = None
    results: ExtractionOutcome | None = None
    pending_job_id: str | None = None
    error: str | None = None
    warnings: list[WarningMessage] = field(default_factory=list)
    dropped: int = 0


async def compare_papers(
    context: ServiceContext,
    paper_ids: list[str],
    *,
    aspects: list[str] | None = None,
) -> CompareOutcome:
    if not 2 <= len(paper_ids) <= 6:
        raise InvalidInputError("compare requires 2 to 6 paper_ids")
    selected_aspects = aspects or list(DEFAULT_ASPECTS)
    unknown = [aspect for aspect in selected_aspects if aspect not in ALLOWED_ASPECTS]
    if unknown:
        raise InvalidInputError(f"Unknown aspects: {', '.join(unknown)}")

    loop = asyncio.get_running_loop()
    deadline = loop.time() + context.settings.ingestion_wait_seconds
    papers: list[Paper] = []
    data_by_paper: dict[str, _PaperData] = {}
    warnings: list[WarningMessage] = []
    pending: list[dict[str, str | int]] = []
    total_dropped = 0

    for paper_id in paper_ids:
        try:
            paper = await get_paper(context.session, paper_id, user=context.user)
        except Exception as exc:
            warnings.append(WarningMessage(code="PAPER_UNAVAILABLE", message=f"{paper_id}: {exc}"))
            continue
        papers.append(paper)
        entry = _PaperData(paper=paper)
        data_by_paper[str(paper.id)] = entry
        remaining = max(0, int(deadline - loop.time()))
        try:
            ingest = await ensure_ingested(context, paper, wait_seconds=remaining)
        except Exception as exc:
            entry.error = str(exc)
            warnings.append(
                WarningMessage(code="INGESTION_FAILED", message=f"{paper.title}: {exc}")
            )
            continue
        if ingest.status == "pending":
            entry.pending_job_id = str(ingest.job.id) if ingest.job else ""
            pending.append(
                {
                    "paper_id": str(paper.id),
                    "job_id": entry.pending_job_id,
                    "retry_after_seconds": context.settings.retry_after_seconds,
                }
            )
            warnings.append(
                WarningMessage(
                    code="INGESTION_PENDING",
                    message=f"{paper.title}: ingestion is still running; retry with the job id.",
                )
            )
            continue
        if ingest.status == "failed":
            entry.error = ingest.job.error if ingest.job else "Ingestion failed"
            warnings.append(
                WarningMessage(
                    code="FULL_TEXT_UNAVAILABLE",
                    message=f"{paper.title}: {entry.error}",
                )
            )
            continue

        try:
            entry.summary = await summarize_paper(context, str(paper.id))
            entry.methodology = await extract_methodology(context, str(paper.id))
            entry.results = await extract_results(context, str(paper.id))
            for outcome in (entry.summary, entry.methodology, entry.results):
                entry.warnings.extend(outcome.warnings)
                entry.dropped += outcome.dropped
            total_dropped += entry.dropped
            warnings.extend(entry.warnings)
        except IngestionPendingError as exc:
            entry.pending_job_id = exc.job_id
            pending.append(
                {
                    "paper_id": str(paper.id),
                    "job_id": exc.job_id,
                    "retry_after_seconds": exc.retry_after_seconds,
                }
            )
        except Exception as exc:
            entry.error = str(exc)
            warnings.append(
                WarningMessage(code="EXTRACTION_FAILED", message=f"{paper.title}: {exc}")
            )

    cells: dict[str, dict[str, CompareCell]] = {}
    for paper in papers:
        entry = data_by_paper[str(paper.id)]
        cells[str(paper.id)] = {aspect: _cell_for(entry, aspect) for aspect in selected_aspects}

    summary = _summary_text(papers, cells, selected_aspects)
    summary_evidence = _summary_evidence(cells)
    matrix = CompareMatrix(
        papers=[str(paper.id) for paper in papers],
        aspects=selected_aspects,
        cells=cells,
        summary=summary,
        summary_provenance="ai_suggested",
        summary_evidence=summary_evidence,
    )
    return CompareOutcome(
        data=matrix,
        papers=papers,
        warnings=_dedupe(warnings),
        pending=pending,
        dropped=total_dropped,
    )


def _fields(outcome: ExtractionOutcome | None) -> list[ExtractedField]:
    if outcome is None:
        return []
    return list(outcome.data.fields)


def _find(outcome: ExtractionOutcome | None, *names: str) -> list[ExtractedField]:
    wanted = set(names)
    return [field for field in _fields(outcome) if field.name in wanted and field.status == "found"]


def _cell_from_fields(fields: list[ExtractedField]) -> CompareCell:
    found = [field for field in fields if field.status == "found" and field.value]
    if not found:
        return CompareCell(status="not_reported", value=None, evidence=[])
    values: list[str] = []
    evidence: list[Evidence] = []
    for item_field in found:
        if item_field.value not in values:
            values.append(str(item_field.value))
        for item in item_field.evidence:
            if item not in evidence:
                evidence.append(item)
    return CompareCell(status="found", value="; ".join(values), evidence=evidence)


def _cell_for(entry: _PaperData, aspect: str) -> CompareCell:
    if aspect == "architecture":
        return _cell_from_fields(
            _find(entry.methodology, "architecture") or _find(entry.methodology, "algorithm")
        )
    # Summary fields are curated from a wider retrieval set and read better in a
    # matrix; results extraction is the fallback when the summary has no value.
    if aspect == "dataset":
        return _cell_from_fields(_find(entry.summary, "dataset") or _find(entry.results, "dataset"))
    if aspect == "metrics":
        return _cell_from_fields(_find(entry.summary, "metrics") or _find(entry.results, "metric"))
    if aspect == "results":
        return _cell_from_fields(_find(entry.summary, "results") or _find(entry.results, "result"))
    return _cell_from_fields(_find(entry.summary, "limitations"))


def _summary_text(
    papers: list[Paper], cells: dict[str, dict[str, CompareCell]], aspects: list[str]
) -> str:
    titles = {str(paper.id): paper.title for paper in papers}
    parts: list[str] = []
    for aspect in aspects:
        found = [
            (titles[paper_id], cells[paper_id][aspect].value)
            for paper_id in titles
            if cells[paper_id][aspect].status == "found"
        ]
        if not found:
            parts.append(f"{aspect}: not reported by any compared paper.")
            continue
        rendered = "; ".join(f"{title}: {value}" for title, value in found)
        parts.append(f"{aspect}: {rendered}")
    text = " | ".join(parts)
    return text[:2000]


def _summary_evidence(cells: dict[str, dict[str, CompareCell]]) -> list[Evidence]:
    evidence: list[Evidence] = []
    seen: set[tuple[str, str, str]] = set()
    for aspect_cells in cells.values():
        for cell in aspect_cells.values():
            for item in cell.evidence:
                key = (item.paper_id, item.chunk_id, item.excerpt)
                if key not in seen:
                    seen.add(key)
                    evidence.append(item)
    return evidence[:20]


def _dedupe(warnings: list[WarningMessage]) -> list[WarningMessage]:
    result: list[WarningMessage] = []
    seen: set[tuple[str, str]] = set()
    for warning in warnings:
        key = (warning.code, warning.message)
        if key not in seen:
            seen.add(key)
            result.append(warning)
    return result
