from __future__ import annotations

from fastapi import APIRouter

from app import __version__
from app.envelope import ok

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return ok({"service": "researchbridge", "version": __version__}).model_dump()
