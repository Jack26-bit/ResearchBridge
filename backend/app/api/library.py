from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.envelope import ok
from app.models.db import User
from app.models.schemas import LibraryItemOut, SaveLibraryRequest
from app.services.library import list_library, remove_from_library, save_to_library
from app.services.papers import paper_out
from app.services.presentation import source_ref, sources_for

router = APIRouter(prefix="/v1/library", tags=["library"])


@router.get("")
async def get_library(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    rows = await list_library(session, user)
    items = [
        LibraryItemOut(
            paper=paper_out(paper),
            saved_from=item.saved_from,
            notes=item.notes,
            saved_at=item.saved_at.isoformat(),
        )
        for item, paper in rows
    ]
    return ok(
        {"items": items},
        sources=sources_for([paper for _, paper in rows]),
    )


@router.post("")
async def save_library_item(
    request: SaveLibraryRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    item, paper = await save_to_library(
        session,
        user,
        paper_id=request.paper_id,
        saved_from=request.saved_from,
        notes=request.notes,
    )
    data = LibraryItemOut(
        paper=paper_out(paper),
        saved_from=item.saved_from,
        notes=item.notes,
        saved_at=item.saved_at.isoformat(),
    )
    return ok(data, sources=[source_ref(paper)])


@router.delete("/{paper_id}")
async def delete_library_item(
    paper_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    paper = await remove_from_library(session, user, paper_id)
    return ok(
        {"paper_id": str(paper.id), "removed": True},
        sources=[source_ref(paper)],
    )
