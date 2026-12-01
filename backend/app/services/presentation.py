from __future__ import annotations

from typing import Any

from app.envelope import ok, partial
from app.models.db import Paper
from app.models.schemas import CompareMatrix, Envelope, SourceRef, WarningMessage
from app.services.papers import paper_out


def source_ref(paper: Paper) -> SourceRef:
    return SourceRef(paper_id=str(paper.id), title=paper.title, url=paper.url)


def sources_for(papers: list[Paper]) -> list[SourceRef]:
    return [source_ref(paper) for paper in papers]


def paper_envelope(paper: Paper, *, warnings: list[WarningMessage] | None = None) -> Envelope:
    return ok(
        paper_out(paper),
        sources=[source_ref(paper)],
        warnings=warnings or [],
    )


def extraction_envelope(
    paper: Paper,
    data: Any,
    *,
    dropped: int,
    warnings: list[WarningMessage],
) -> Envelope:
    builder = partial if dropped else ok
    return builder(
        data,
        sources=[source_ref(paper)],
        warnings=_warnings(warnings, dropped),
    )


def answer_envelope(
    paper: Paper,
    data: Any,
    *,
    dropped: int,
    warnings: list[WarningMessage],
) -> Envelope:
    builder = partial if dropped else ok
    return builder(
        data,
        sources=[source_ref(paper)],
        warnings=_warnings(warnings, dropped),
    )


def compare_envelope(
    matrix: CompareMatrix,
    *,
    papers: list[Paper],
    pending: list[dict[str, str | int]],
    dropped: int,
    warnings: list[WarningMessage],
) -> Envelope:
    data = matrix.model_dump(mode="json")
    if pending:
        data["pending"] = pending
    builder = partial if dropped or pending else ok
    return builder(
        data,
        sources=sources_for(papers),
        warnings=_warnings(warnings, dropped, pending=bool(pending)),
    )


def _warnings(
    warnings: list[WarningMessage],
    dropped: int,
    *,
    pending: bool = False,
) -> list[WarningMessage]:
    items = list(warnings)
    if dropped and not any(item.code == "PARTIAL_EXTRACTION" for item in items):
        items.append(
            WarningMessage(
                code="PARTIAL_EXTRACTION",
                message=f"The evidence verifier dropped {dropped} item(s).",
            )
        )
    if pending and not any(item.code == "INGESTION_PENDING" for item in items):
        items.append(
            WarningMessage(
                code="INGESTION_PENDING",
                message="At least one paper is still being ingested.",
            )
        )
    return items
