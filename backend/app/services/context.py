from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.acquisition.service import AcquisitionService
from app.config import Settings, get_settings
from app.llm import build_llm_provider
from app.llm.base import LLMProvider
from app.models.db import User
from app.processing.embeddings import EmbeddingProvider, build_embedding_provider

_acquisition: AcquisitionService | None = None
_embeddings: EmbeddingProvider | None = None
_llm: LLMProvider | None = None


def get_shared_acquisition() -> AcquisitionService:
    global _acquisition
    if _acquisition is None:
        _acquisition = AcquisitionService()
    return _acquisition


def get_shared_embeddings() -> EmbeddingProvider:
    global _embeddings
    if _embeddings is None:
        _embeddings = build_embedding_provider()
    return _embeddings


def get_shared_llm() -> LLMProvider:
    global _llm
    if _llm is None:
        _llm = build_llm_provider()
    return _llm


@dataclass
class ServiceContext:
    session: AsyncSession
    settings: Settings
    acquisition: AcquisitionService
    embeddings: EmbeddingProvider
    llm: LLMProvider
    user: User | None = None
    session_factory: async_sessionmaker[AsyncSession] | None = None


def build_context(
    session: AsyncSession,
    *,
    user: User | None = None,
    settings: Settings | None = None,
    acquisition: AcquisitionService | None = None,
    embeddings: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> ServiceContext:
    cfg = settings or get_settings()
    return ServiceContext(
        session=session,
        settings=cfg,
        acquisition=acquisition or get_shared_acquisition(),
        embeddings=embeddings or get_shared_embeddings(),
        llm=llm or get_shared_llm(),
        user=user,
        session_factory=session_factory,
    )
