from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Chunk, Section
from app.processing.embeddings import EmbeddingProvider


@dataclass
class RetrievedChunk:
    chunk: Chunk
    section_name: str
    score: float


async def retrieve_chunks(
    session: AsyncSession,
    embeddings: EmbeddingProvider,
    query: str,
    *,
    paper_ids: list | None = None,
    sections: list[str] | None = None,
    limit: int = 8,
) -> list[RetrievedChunk]:
    if not query.strip():
        return []
    query_vector = await embeddings.embed_query(query)
    dialect = session.get_bind().dialect.name
    base = (
        select(Chunk, Section.name)
        .join(Section, Chunk.section_id == Section.id)
        .where(Chunk.embedding_model == embeddings.model_name)
        .where(Section.name != "references")
    )
    if paper_ids:
        base = base.where(Chunk.paper_id.in_(paper_ids))
    if sections:
        base = base.where(Section.name.in_(sections))

    if dialect == "postgresql":
        statement = base.order_by(Chunk.embedding.cosine_distance(query_vector)).limit(limit)
        rows = (await session.execute(statement)).all()
        return [
            RetrievedChunk(chunk=chunk, section_name=section_name, score=0.0)
            for chunk, section_name in rows
        ]

    # SQLite/test fallback: small candidate sets are ranked in Python.
    rows = (await session.execute(base.limit(max(limit * 50, 200)))).all()
    scored: list[RetrievedChunk] = []
    for chunk, section_name in rows:
        score = _cosine(query_vector, chunk.embedding or [])
        scored.append(RetrievedChunk(chunk=chunk, section_name=section_name, score=score))
    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:limit]


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)
