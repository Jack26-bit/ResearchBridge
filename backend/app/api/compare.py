from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.intelligence.compare import compare_papers
from app.models.db import User
from app.models.schemas import CompareRequest
from app.services.context import build_context
from app.services.presentation import compare_envelope

router = APIRouter(prefix="/v1", tags=["compare"])


@router.post("/compare")
async def compare(
    request: CompareRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    context = build_context(session, user=user)
    outcome = await compare_papers(
        context,
        request.paper_ids,
        aspects=request.aspects,
    )
    return compare_envelope(
        outcome.data,
        papers=outcome.papers,
        pending=outcome.pending,
        dropped=outcome.dropped,
        warnings=outcome.warnings,
    )
