from __future__ import annotations

from dataclasses import dataclass, field

from app.acquisition.base import PaperCandidate
from app.errors import InvalidInputError
from app.models.db import Paper
from app.models.schemas import (
    CitationDirection,
    CitationItem,
    CitationsData,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.papers import get_paper


@dataclass
class CitationsOutcome:
    data: CitationsData
    paper: Paper
    warnings: list[WarningMessage] = field(default_factory=list)


def _dedupe(candidates: list[PaperCandidate]) -> list[PaperCandidate]:
    result: list[PaperCandidate] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = (
            f"doi:{candidate.doi}"
            if candidate.doi
            else f"arxiv:{candidate.arxiv_id}"
            if candidate.arxiv_id
            else f"title:{candidate.title.casefold()}:{candidate.year or ''}"
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return result


def _item(candidate: PaperCandidate, relationship: str) -> CitationItem:
    return CitationItem(
        title=candidate.title,
        authors=candidate.author_names(),
        year=candidate.year,
        venue=candidate.venue,
        doi=candidate.doi,
        arxiv_id=candidate.arxiv_id,
        url=candidate.url,
        source=candidate.source,
        relationship=relationship,
    )


async def _semantic_scholar(
    context: ServiceContext,
    identifier: str,
    *,
    direction: str,
    limit: int,
) -> list[PaperCandidate]:
    client = context.acquisition.clients.get("semanticscholar")
    method_name = "get_references" if direction == "references" else "get_citations"
    method = getattr(client, method_name, None)
    if method is None:
        raise RuntimeError("Semantic Scholar citation lookup is unavailable")
    return await method(identifier, limit=limit)


async def _openalex(
    context: ServiceContext,
    doi: str | None,
    *,
    direction: str,
    limit: int,
) -> list[PaperCandidate]:
    client = context.acquisition.clients.get("openalex")
    method_name = "get_references" if direction == "references" else "get_citations"
    method = getattr(client, method_name, None)
    if method is None:
        raise RuntimeError("OpenAlex citation lookup is unavailable")
    return await method(doi, limit=limit)


async def _fetch_direction(
    context: ServiceContext,
    paper: Paper,
    *,
    direction: str,
    limit: int,
) -> tuple[list[PaperCandidate], list[WarningMessage]]:
    warnings: list[WarningMessage] = []
    identifier = paper.arxiv_id or paper.doi or paper.url or str(paper.id)
    try:
        candidates = await _semantic_scholar(
            context,
            identifier,
            direction=direction,
            limit=limit,
        )
    except Exception as exc:
        candidates = []
        warnings.append(
            WarningMessage(
                code="SOURCE_UNAVAILABLE",
                message=f"Semantic Scholar {direction} lookup failed: {exc}",
            )
        )

    if candidates:
        return _dedupe(candidates), warnings

    if paper.doi:
        try:
            fallback = await _openalex(
                context,
                paper.doi,
                direction=direction,
                limit=limit,
            )
        except Exception as exc:
            warnings.append(
                WarningMessage(
                    code="SOURCE_FALLBACK_FAILED",
                    message=f"OpenAlex {direction} fallback failed: {exc}",
                )
            )
        else:
            if fallback:
                warnings.append(
                    WarningMessage(
                        code="SOURCE_FALLBACK",
                        message=(
                            f"Used OpenAlex for {direction} because Semantic Scholar "
                            "returned no records."
                        ),
                    )
                )
                return _dedupe(fallback), warnings

    return [], warnings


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


async def find_citations(
    context: ServiceContext,
    paper_id: str,
    *,
    direction: CitationDirection = "both",
    limit: int = 20,
) -> CitationsOutcome:
    if direction not in {"references", "citing", "both"}:
        raise InvalidInputError("direction must be references, citing or both")
    if not 1 <= limit <= 100:
        raise InvalidInputError("limit must be between 1 and 100")

    paper = await get_paper(context.session, paper_id, user=context.user)
    references: list[PaperCandidate] = []
    citing: list[PaperCandidate] = []
    warnings: list[WarningMessage] = []

    if direction in {"references", "both"}:
        references, found_warnings = await _fetch_direction(
            context,
            paper,
            direction="references",
            limit=limit,
        )
        warnings.extend(found_warnings)
    if direction in {"citing", "both"}:
        citing, found_warnings = await _fetch_direction(
            context,
            paper,
            direction="citing",
            limit=limit,
        )
        warnings.extend(found_warnings)

    if not references and not citing and not warnings:
        warnings.append(
            WarningMessage(
                code="NO_CITATIONS",
                message="No references or citing papers were returned for this paper.",
            )
        )

    data = CitationsData(
        paper_id=str(paper.id),
        direction=direction,
        references=[_item(item, "reference") for item in references],
        citing=[_item(item, "citing") for item in citing],
    )
    return CitationsOutcome(
        data=data,
        paper=paper,
        warnings=_dedupe_warnings(warnings),
    )
