"""store extraction provenance

Revision ID: 0002_extraction_provenance
Revises: 0001_initial
Create Date: 2026-12-02
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_extraction_provenance"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "extractions",
        sa.Column(
            "support_prompt_version",
            sa.Text(),
            nullable=False,
            server_default="evidence_support.v1",
        ),
    )
    op.add_column(
        "extractions",
        sa.Column("temperature", sa.Float(), nullable=False, server_default="0.0"),
    )
    op.drop_constraint("uq_extractions_cache", "extractions", type_="unique")
    op.create_unique_constraint(
        "uq_extractions_cache",
        "extractions",
        [
            "paper_id",
            "kind",
            "prompt_version",
            "support_prompt_version",
            "model",
        ],
    )


def downgrade() -> None:
    op.drop_constraint("uq_extractions_cache", "extractions", type_="unique")
    op.create_unique_constraint(
        "uq_extractions_cache",
        "extractions",
        ["paper_id", "kind", "prompt_version"],
    )
    op.drop_column("extractions", "temperature")
    op.drop_column("extractions", "support_prompt_version")
