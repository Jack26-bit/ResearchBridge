from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.errors import AppError, IngestionPendingError, InvalidInputError
from app.intelligence.future_scope import extract_future_scope
from app.models.db import Paper
from app.models.schemas import (
    ResearchGap,
    ResearchGapsData,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.papers import get_paper, search_papers


@dataclass
class ResearchGapsOutcome:
    data: ResearchGapsData
    papers: list[Paper] = field(default_factory=list)
    warnings: list[WarningMessage] = field(default_factory=list)


def _key(value: str) -> str:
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


async def find_research_gaps(
    context: ServiceContext,
    *,
    paper_ids: list[str] | None = None,
    topic: str | None = None,
    max_items: int = 10,
) -> ResearchGapsOutcome:
    if not paper_ids and not (topic and topic.strip()):
        raise InvalidInputError("paper_ids or topic is required")
    if not 1 <= max_items <= 20:
        raise InvalidInputError("max_items must be between 1 and 20")

    warnings: list[WarningMessage] = []
    papers: list[Paper] = []
    if paper_ids:
        for paper_id in paper_ids[:10]:
            try:
                papers.append(await get_paper(context.session, paper_id, user=context.user))
            except AppError as exc:
                warnings.append(
                    WarningMessage(
                        code=exc.code,
                        message=f"{paper_id}: {exc.message}",
                    )
                )
    else:
        results, search_warnings, found = await search_papers(
            context,
            query=(topic or "").strip(),
            limit=5,
        )
        warnings.extend(search_warnings)
        papers = list(found)
        if not results:
            warnings.append(
                WarningMessage(
                    code="NO_PAPERS",
                    message="No papers were found for this topic.",
                )
            )

    gaps: list[ResearchGap] = []
    seen: set[tuple[str, str]] = set()
    for paper in papers:
        try:
            scope = await extract_future_scope(context, str(paper.id))
        except IngestionPendingError as exc:
            warnings.append(
                WarningMessage(
                    code="INGESTION_PENDING",
                    message=f"{paper.title}: ingestion is still running ({exc.job_id}).",
                )
            )
            continue
        except Exception as exc:
            warnings.append(
                WarningMessage(
                    code="FUTURE_SCOPE_FAILED",
                    message=f"{paper.title}: {exc}",
                )
            )
            continue
        warnings.extend(scope.warnings)
        for item in scope.data.items:
            key = (str(paper.id), _key(item.text))
            if key in seen:
                continue
            seen.add(key)
            gaps.append(
                ResearchGap(
                    text=item.text,
                    type=item.type,
                    paper_id=str(paper.id),
                    paper_title=paper.title,
                    evidence=item.evidence,
                    confidence=item.confidence,
                )
            )
            if len(gaps) >= max_items:
                break
        if len(gaps) >= max_items:
            break

    if not gaps:
        warnings.append(
            WarningMessage(
                code="NO_RESEARCH_GAPS",
                message="No verified research gaps were found in the selected papers.",
            )
        )

    return ResearchGapsOutcome(
        data=ResearchGapsData(
            topic=(topic or "").strip() or None,
            paper_ids=[str(paper.id) for paper in papers],
            gaps=gaps,
        ),
        papers=papers,
        warnings=_dedupe_warnings(warnings),
    )
