r"""Ingest the three papers used by the MCP demo.

Run after migrations and the seed script:

    .\.venv\Scripts\python.exe demo\ingest_demo.py
"""

from __future__ import annotations

import asyncio
import sys
import time

from sqlalchemy import func, select

from app.config import get_settings
from app.db import session_scope
from app.models.db import Chunk, Section
from app.services.auth import get_user_by_token
from app.services.context import build_context
from app.services.ingestion import ensure_ingested
from app.services.papers import get_paper_any_identifier

DEMO_ARXIV_IDS = ("1706.03762", "1810.04805", "2005.11401")


async def run() -> int:
    settings = get_settings()
    if not settings.researchbridge_api_token:
        print("RESEARCHBRIDGE_API_TOKEN is not set; run the seed script first.")
        return 2
    failures = 0
    async with session_scope() as session:
        user = await get_user_by_token(session, settings.researchbridge_api_token)
        context = build_context(session, user=user)
        for arxiv_id in DEMO_ARXIV_IDS:
            paper = await get_paper_any_identifier(context, arxiv_id, user=user)
            started = time.perf_counter()
            outcome = await ensure_ingested(context, paper, wait_seconds=300)
            elapsed = time.perf_counter() - started
            chunks = await session.scalar(
                select(func.count()).select_from(Chunk).where(Chunk.paper_id == paper.id)
            )
            sections = await session.scalar(
                select(func.count()).select_from(Section).where(Section.paper_id == paper.id)
            )
            print(
                f"{arxiv_id} | {outcome.status} | {paper.id} | "
                f"{elapsed:.1f}s | sections={sections} chunks={chunks} | "
                f"access={paper.access_status} | job={outcome.job.id if outcome.job else None}"
            )
            for warning in outcome.warnings:
                print(f"  warning [{warning.code}] {warning.message}")
            if outcome.status == "failed":
                failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(run()))
    except KeyboardInterrupt:
        sys.exit(130)
