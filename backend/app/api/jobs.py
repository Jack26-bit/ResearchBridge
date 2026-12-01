from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db import get_session
from app.envelope import ok
from app.models.db import User
from app.models.schemas import JobOut
from app.services.papers import get_job, get_paper
from app.services.presentation import source_ref

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])


@router.get("/{job_id}")
async def job_status(
    job_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    job = await get_job(session, job_id)
    sources = []
    if job.paper_id is not None:
        paper = await get_paper(session, str(job.paper_id), user=user)
        sources.append(source_ref(paper))
    data = JobOut(
        id=str(job.id),
        paper_id=str(job.paper_id) if job.paper_id else None,
        status=job.status,
        error=job.error,
        created_at=job.created_at.isoformat(),
    )
    return ok(data, sources=sources)
