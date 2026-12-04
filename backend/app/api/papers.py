from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.envelope import ok, partial
from app.intelligence.ask import ask_paper
from app.intelligence.citations import find_citations
from app.intelligence.equations import explain_equation
from app.intelligence.extraction import (
    extract_methodology,
    extract_results,
    summarize_paper,
)
from app.intelligence.future_scope import extract_future_scope
from app.intelligence.implementations import find_implementation
from app.models.db import User
from app.models.schemas import (
    AskRequest,
    CitationDirection,
    EquationRequest,
    IngestPendingData,
    ResolveRequest,
    WarningMessage,
)
from app.services.context import build_context
from app.services.ingestion import ensure_ingested
from app.services.papers import (
    create_upload,
    get_paper,
    list_sections,
    paper_out,
    resolve_paper,
    search_papers,
)
from app.services.presentation import (
    answer_envelope,
    extraction_envelope,
    paper_envelope,
    source_ref,
)

router = APIRouter(prefix="/v1/papers", tags=["papers"])


@router.get("/search")
async def search(
    query: Annotated[str, Query(min_length=1, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    year_from: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    sources: Annotated[list[str] | None, Query()] = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    results, warnings, papers = await search_papers(
        context,
        query=query,
        limit=limit,
        year_from=year_from,
        sources=sources,
    )
    return ok(
        {"query": query, "results": results},
        sources=[source_ref(paper) for paper in papers],
        warnings=warnings,
    )


@router.post("/resolve")
async def resolve(
    request: ResolveRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    paper = await resolve_paper(context, request)
    return paper_envelope(paper)


@router.post("/upload", status_code=202)
async def upload(
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    authors: Annotated[str | None, Form()] = None,
    year: Annotated[int | None, Form()] = None,
    doi: Annotated[str | None, Form()] = None,
    arxiv_id: Annotated[str | None, Form()] = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    content = await file.read()
    paper, job, warnings = await create_upload(
        context,
        filename=file.filename,
        content=content,
        title=title,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
    )
    # `create_upload` only queues the job; scheduling starts the background
    # worker. wait_seconds=0 returns immediately while ingestion continues.
    await ensure_ingested(context, paper, wait_seconds=0)
    pending = IngestPendingData(
        paper_id=str(paper.id),
        job_id=str(job.id),
        retry_after_seconds=context.settings.retry_after_seconds,
        retry_hint=f"Poll /v1/jobs/{job.id}",
    )
    warnings.append(
        WarningMessage(
            code="INGESTION_PENDING",
            message="Upload accepted; ingestion is queued.",
        )
    )
    data = {"paper": paper_out(paper), **pending.model_dump()}
    payload = partial(data, sources=[source_ref(paper)], warnings=warnings)
    return JSONResponse(status_code=202, content=payload.model_dump(mode="json"))


@router.get("/{paper_id}")
async def paper_detail(
    paper_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    return paper_envelope(paper)


@router.get("/{paper_id}/sections")
async def paper_sections(
    paper_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    sections = await list_sections(session, paper, user)
    return ok(
        {
            "paper_id": str(paper.id),
            "sections": [section.model_dump() for section in sections],
        },
        sources=[source_ref(paper)],
    )


@router.get("/{paper_id}/summary")
async def paper_summary(
    paper_id: str,
    mode: Literal["skim", "understand", "reproduce"] = "skim",
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await summarize_paper(context, paper_id, mode=mode)
    return extraction_envelope(
        paper,
        outcome.data,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )


@router.get("/{paper_id}/methodology")
async def paper_methodology(
    paper_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await extract_methodology(context, paper_id)
    return extraction_envelope(
        paper,
        outcome.data,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )


@router.get("/{paper_id}/results")
async def paper_results(
    paper_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await extract_results(context, paper_id)
    return extraction_envelope(
        paper,
        outcome.data,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )


@router.get("/{paper_id}/future-scope")
async def paper_future_scope(
    paper_id: str,
    include_limitations: bool = True,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await extract_future_scope(
        context,
        paper_id,
        include_limitations=include_limitations,
    )
    return extraction_envelope(
        paper,
        outcome.data,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )


@router.get("/{paper_id}/citations")
async def paper_citations(
    paper_id: str,
    direction: CitationDirection = "both",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await find_citations(
        context,
        paper_id,
        direction=direction,
        limit=limit,
    )
    return ok(
        outcome.data,
        sources=[source_ref(outcome.paper)],
        warnings=outcome.warnings,
    )


@router.get("/{paper_id}/implementations")
async def paper_implementations(
    paper_id: str,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await find_implementation(context, paper_id, limit=limit)
    return ok(
        outcome.data,
        sources=[source_ref(outcome.paper)],
        warnings=outcome.warnings,
    )


@router.post("/{paper_id}/equations/explain")
async def paper_equation(
    paper_id: str,
    request: EquationRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await explain_equation(context, paper_id, equation=request.equation)
    builder = partial if outcome.dropped else ok
    return builder(
        outcome.data,
        sources=[source_ref(paper)],
        warnings=outcome.warnings,
    )


@router.post("/{paper_id}/ask")
async def paper_ask(
    paper_id: str,
    request: AskRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await get_paper(session, paper_id, user=user)
    context = build_context(session, user=user)
    outcome = await ask_paper(
        context,
        paper_id,
        question=request.question,
        sections=request.sections,
    )
    return answer_envelope(
        paper,
        outcome.data,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )
