from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.envelope import ok
from app.intelligence.gaps import find_research_gaps
from app.models.db import User
from app.models.schemas import ResearchGapsRequest
from app.services.context import build_context
from app.services.presentation import sources_for

router = APIRouter(prefix="/v1/research-gaps", tags=["research-gaps"])


@router.post("")
async def research_gaps(
    request: ResearchGapsRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await find_research_gaps(
        context,
        paper_ids=request.paper_ids,
        topic=request.topic,
        max_items=request.max_items,
    )
    return ok(
        outcome.data,
        sources=sources_for(outcome.papers),
        warnings=outcome.warnings,
    )
