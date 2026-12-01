from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import UnauthorizedError
from app.models.db import User


def hash_token(token: str, pepper: str | None = None) -> str:
    effective_pepper = get_settings().token_hash_pepper if pepper is None else pepper
    return hashlib.sha256(f"{effective_pepper}{token}".encode()).hexdigest()


async def get_user_by_token(session: AsyncSession, token: str) -> User:
    if not token:
        raise UnauthorizedError()
    token_hash = hash_token(token)
    user = await session.scalar(select(User).where(User.api_token_hash == token_hash))
    if user is None:
        raise UnauthorizedError()
    return user


async def create_user_with_token(
    session: AsyncSession,
    *,
    email: str,
    token: str,
) -> User:
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        existing.api_token_hash = hash_token(token)
        await session.commit()
        return existing
    user = User(email=email, api_token_hash=hash_token(token))
    session.add(user)
    await session.commit()
    return user
