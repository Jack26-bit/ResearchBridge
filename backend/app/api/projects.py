from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.envelope import ok, partial
from app.intelligence.project import analyse_project
from app.intelligence.suggestions import suggest_improvements
from app.models.db import User
from app.models.schemas import ProjectAnalyseRequest, SuggestImprovementsRequest
from app.services.context import build_context
from app.services.presentation import sources_for

router = APIRouter(prefix="/v1/projects", tags=["projects"])


@router.post("/analyse")
async def project_analyse(
    request: ProjectAnalyseRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await analyse_project(
        context,
        summary=request.summary,
        files=request.files,
    )
    return ok(outcome.data, warnings=outcome.warnings)


@router.post("/suggestions")
async def project_suggestions(
    request: SuggestImprovementsRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await suggest_improvements(
        context,
        request.project_context,
        request.paper_ids,
        max_items=request.max_items,
    )
    builder = partial if outcome.dropped else ok
    return builder(
        outcome.data,
        sources=sources_for(outcome.papers),
        warnings=outcome.warnings,
    )
