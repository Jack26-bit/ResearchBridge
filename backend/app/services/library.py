from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import InvalidInputError, NotFoundError
from app.models.db import LibraryItem, Paper, User
from app.services.papers import ensure_paper_access, get_paper


def parse_paper_id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise InvalidInputError("paper_id must be a UUID") from exc


async def list_library(session: AsyncSession, user: User) -> list[tuple[LibraryItem, Paper]]:
    rows = (
        await session.execute(
            select(LibraryItem, Paper)
            .join(Paper, LibraryItem.paper_id == Paper.id)
            .where(LibraryItem.user_id == user.id)
            .order_by(LibraryItem.saved_at.desc())
        )
    ).all()
    return [(item, paper) for item, paper in rows]


async def save_to_library(
    session: AsyncSession,
    user: User,
    *,
    paper_id: str,
    saved_from: str = "web",
    notes: str | None = None,
) -> tuple[LibraryItem, Paper]:
    paper = await get_paper(session, paper_id, user=user)
    parsed_id = paper.id
    item = await session.get(LibraryItem, (user.id, parsed_id))
    if item is None:
        item = LibraryItem(
            user_id=user.id,
            paper_id=parsed_id,
            saved_from=saved_from,
            notes=notes,
        )
        session.add(item)
    else:
        item.saved_from = saved_from or item.saved_from
        if notes is not None:
            item.notes = notes
    await session.commit()
    await session.refresh(item)
    return item, paper


async def remove_from_library(session: AsyncSession, user: User, paper_id: str) -> Paper:
    parsed_id = parse_paper_id(paper_id)
    paper = await session.get(Paper, parsed_id)
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} was not found")
    ensure_paper_access(paper, user)
    result = await session.execute(
        delete(LibraryItem).where(
            LibraryItem.user_id == user.id,
            LibraryItem.paper_id == parsed_id,
        )
    )
    if result.rowcount == 0:
        raise NotFoundError("Paper is not in the library")
    await session.commit()
    return paper
