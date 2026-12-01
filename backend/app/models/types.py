from __future__ import annotations

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB


def EmbeddingVector(dimensions: int):  # noqa: N802 - used as a column type factory
    """pgvector on PostgreSQL, JSON-encoded vectors on SQLite test databases.

    A TypeDecorator would hide ``Vector.cosine_distance`` from PostgreSQL
    queries, so use ``with_variant`` instead: the base type keeps pgvector's
    comparator and SQLite still stores vectors as JSON arrays.
    """
    return Vector(dimensions).with_variant(JSON(), "sqlite")


JSONType = JSON().with_variant(JSONB(), "postgresql")
