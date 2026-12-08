from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.acquisition.base import PaperCandidate
from app.acquisition.service import AcquisitionService
from app.config import Settings, get_settings
from app.db import get_session_factory
from app.errors import AppError
from app.llm.base import LLMProvider
from app.models.db import Chunk, IngestionJob, Paper, Section
from app.models.schemas import WarningMessage
from app.processing.chunking import chunk_sections, chunk_text
from app.processing.embeddings import EmbeddingProvider
from app.processing.pdf import extract_pdf, sanitize_text
from app.processing.sections import SECTION_TAXONOMY
from app.services.context import (
    ServiceContext,
    get_shared_acquisition,
    get_shared_embeddings,
    get_shared_llm,
)

logger = logging.getLogger(__name__)

_INGEST_LOCKS: dict[uuid.UUID, asyncio.Lock] = {}
_BACKGROUND_TASKS: dict[uuid.UUID, asyncio.Task[None]] = {}


def _lock_for(paper_id: uuid.UUID) -> asyncio.Lock:
    lock = _INGEST_LOCKS.get(paper_id)
    if lock is None:
        lock = asyncio.Lock()
        _INGEST_LOCKS[paper_id] = lock
    return lock


@dataclass
class IngestOutcome:
    status: Literal["done", "pending", "failed"]
    paper: Paper
    job: IngestionJob | None = None
    warnings: list[WarningMessage] = field(default_factory=list)
    abstract_only: bool = False


async def has_chunks(session: AsyncSession, paper_id: uuid.UUID) -> bool:
    count = await session.scalar(
        select(func.count()).select_from(Chunk).where(Chunk.paper_id == paper_id)
    )
    return bool(count)


async def _latest_job(session: AsyncSession, paper_id: uuid.UUID) -> IngestionJob | None:
    return await session.scalar(
        select(IngestionJob)
        .where(IngestionJob.paper_id == paper_id)
        .order_by(IngestionJob.created_at.desc())
        .limit(1)
    )


async def _new_job(session: AsyncSession, paper_id: uuid.UUID) -> IngestionJob:
    job = IngestionJob(paper_id=paper_id, status="queued")
    session.add(job)
    await session.commit()
    await session.refresh(job)
    return job


async def ensure_ingested(
    context: ServiceContext,
    paper: Paper,
    *,
    wait_seconds: int | None = None,
) -> IngestOutcome:
    """Index a paper lazily, waiting at most ``wait_seconds`` for the job.

    Ingestion always runs in a background task with its own session. The
    caller polls the job for the wait budget; if the budget runs out it gets
    ``pending`` plus the job id and the worker keeps going.
    """
    session = context.session
    wait = context.settings.ingestion_wait_seconds if wait_seconds is None else wait_seconds

    if await has_chunks(session, paper.id):
        return await _done_outcome(session, paper)

    job = await _latest_job(session, paper.id)
    if job is None or job.status in {"done", "failed"}:
        job = await _new_job(session, paper.id)
    _schedule_ingestion(context, paper, job)

    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(wait, 0)
    while True:
        if await has_chunks(session, paper.id):
            return await _done_outcome(session, paper)
        state = await _job_state(session, job.id)
        if state is not None and state[0] == "failed":
            await session.refresh(paper)
            failed_job = await session.get(IngestionJob, job.id)
            if failed_job is not None:
                await session.refresh(failed_job)
            return IngestOutcome(
                status="failed",
                paper=paper,
                job=failed_job,
                warnings=_access_warnings(paper)
                + [
                    WarningMessage(
                        code="FULL_TEXT_UNAVAILABLE",
                        message=(state[1] or "Full text could not be ingested."),
                    )
                ],
                abstract_only=paper.access_status == "abstract_only",
            )
        remaining = deadline - loop.time()
        if remaining <= 0:
            return IngestOutcome(
                status="pending",
                paper=paper,
                job=job,
                warnings=[
                    WarningMessage(
                        code="INGESTION_PENDING",
                        message="Ingestion is still running; retry with the job id.",
                    )
                ],
                abstract_only=paper.access_status == "abstract_only",
            )
        await asyncio.sleep(min(0.25, remaining))


async def _job_state(session: AsyncSession, job_id: uuid.UUID) -> tuple[str, str | None] | None:
    row = (
        await session.execute(
            select(IngestionJob.status, IngestionJob.error).where(IngestionJob.id == job_id)
        )
    ).first()
    return (row[0], row[1]) if row is not None else None


async def _done_outcome(session: AsyncSession, paper: Paper) -> IngestOutcome:
    await session.refresh(paper)
    job = await _latest_job(session, paper.id)
    if job is not None and job.status != "done":
        job.status = "done"
        await session.commit()
        await session.refresh(job)
    warnings = _access_warnings(paper)
    if job is not None and job.error:
        warnings.append(WarningMessage(code="FULL_TEXT_UNAVAILABLE", message=job.error))
    return IngestOutcome(
        status="done",
        paper=paper,
        job=job,
        warnings=warnings,
        abstract_only=paper.access_status == "abstract_only",
    )


def _schedule_ingestion(context: ServiceContext, paper: Paper, job: IngestionJob) -> None:
    existing = _BACKGROUND_TASKS.get(paper.id)
    if existing is not None and not existing.done():
        return
    factory = context.session_factory or get_session_factory()
    task = asyncio.create_task(
        _background_ingest(
            str(job.id),
            factory,
            context.settings,
            context.acquisition,
            context.embeddings,
            context.llm,
        )
    )
    _BACKGROUND_TASKS[paper.id] = task
    task.add_done_callback(lambda _: _BACKGROUND_TASKS.pop(paper.id, None))


def _access_warnings(paper: Paper) -> list[WarningMessage]:
    if paper.access_status == "abstract_only":
        return [
            WarningMessage(
                code="ABSTRACT_ONLY",
                message="Only the abstract is indexed; the answer is limited to abstract text.",
            )
        ]
    return []


async def _run_ingestion(context: ServiceContext, paper: Paper, job: IngestionJob) -> None:
    session = context.session
    job.status = "running"
    job.error = None
    await session.commit()

    try:
        content: bytes | None = None
        if paper.access_status == "upload" or paper.source == "upload":
            path = context.settings.pdf_dir / f"{paper.id}.pdf"
            if path.exists():
                content = path.read_bytes()
        if content is None:
            pdf_url = await _resolve_pdf_url(context, paper)
            if pdf_url:
                candidate = PaperCandidate(
                    source=paper.source,
                    title=paper.title,
                    pdf_url=pdf_url,
                    arxiv_id=paper.arxiv_id,
                    doi=paper.doi,
                    access_status="full_text",
                )
                try:
                    content = await context.acquisition.download_pdf(candidate)
                    paper.pdf_url = pdf_url
                except Exception as exc:
                    await _fallback_or_fail(
                        context,
                        paper,
                        job,
                        f"PDF download failed: {exc}",
                    )
                    return
        if content is None:
            await _fallback_or_fail(
                context,
                paper,
                job,
                "No open-access PDF is available for this paper.",
            )
            return

        document = extract_pdf(content)
        if document.title and paper.title in {"Untitled upload", ""}:
            paper.title = document.title
        if document.authors and paper.authors == [{"name": "Unknown"}]:
            paper.authors = document.authors
        if paper.source != "upload":
            context.settings.pdf_dir.mkdir(parents=True, exist_ok=True)
            (context.settings.pdf_dir / f"{paper.id}.pdf").write_bytes(content)

        await session.execute(delete(Chunk).where(Chunk.paper_id == paper.id))
        await session.execute(delete(Section).where(Section.paper_id == paper.id))
        section_rows: dict[tuple[str, int], Section] = {}
        for extracted in document.sections:
            section = Section(
                paper_id=paper.id,
                name=extracted.name if extracted.name in SECTION_TAXONOMY else "other",
                ordinal=extracted.ordinal,
                page_start=extracted.page_start,
                page_end=extracted.page_end,
                text=sanitize_text(extracted.text),
            )
            session.add(section)
            section_rows[(section.name, section.ordinal)] = section
        await session.flush()

        drafts = chunk_sections(document.sections, settings=context.settings)
        if not drafts:
            await _fallback_or_fail(context, paper, job, "PDF contained no indexable text.")
            return
        vectors = await context.embeddings.embed_documents([draft.text for draft in drafts])
        for draft, vector in zip(drafts, vectors, strict=True):
            section = section_rows.get((draft.section_name, draft.section_ordinal))
            if section is None:
                continue
            session.add(
                Chunk(
                    paper_id=paper.id,
                    section_id=section.id,
                    page_start=draft.page_start,
                    page_end=draft.page_end,
                    text=draft.text,
                    embedding=vector,
                    embedding_model=context.embeddings.model_name,
                )
            )
        if paper.source == "upload":
            paper.access_status = "upload"
        else:
            paper.access_status = "full_text"
        job.status = "done"
        job.error = None
        await session.commit()
    except AppError as exc:
        await session.rollback()
        await _fallback_or_fail(context, paper, job, exc.message)
    except Exception as exc:
        await session.rollback()
        await _fallback_or_fail(context, paper, job, f"Ingestion failed: {exc}")


async def _resolve_pdf_url(context: ServiceContext, paper: Paper) -> str | None:
    """Return a PDF URL only when the paper is open access or an arXiv record.

    A metadata source can attach a publisher PDF link to an abstract-only
    record. Downloading that link would bypass a paywall, so the stored
    ``pdf_url`` is trusted only when ``access_status`` says the full text is
    open. Abstract-only DOI records are re-resolved and the candidate must
    explicitly report open full text.
    """
    if paper.access_status == "full_text" and paper.pdf_url:
        return paper.pdf_url
    if paper.arxiv_id:
        paper.pdf_url = f"https://arxiv.org/pdf/{paper.arxiv_id}.pdf"
        await context.session.commit()
        return paper.pdf_url
    if paper.doi:
        try:
            candidate = await context.acquisition.get_by_doi(paper.doi)
        except Exception:
            candidate = None
        if (
            candidate
            and candidate.access_status == "full_text"
            and candidate.pdf_url
        ):
            paper.pdf_url = candidate.pdf_url
            await context.session.commit()
            return candidate.pdf_url
    return None


async def _fallback_or_fail(
    context: ServiceContext, paper: Paper, job: IngestionJob, reason: str
) -> None:
    session = context.session
    # Rollback expires every loaded attribute, so keep the ids first.
    paper_id = paper.id
    job_id = job.id
    await session.rollback()
    paper = await session.get(Paper, paper_id)
    job = await session.get(IngestionJob, job_id)
    if paper is None or job is None:
        return
    if not paper.abstract:
        job.status = "failed"
        job.error = reason
        await session.commit()
        return

    try:
        await session.execute(delete(Chunk).where(Chunk.paper_id == paper.id))
        await session.execute(delete(Section).where(Section.paper_id == paper.id))
        abstract = sanitize_text(paper.abstract)
        section = Section(
            paper_id=paper.id,
            name="abstract",
            ordinal=1,
            page_start=None,
            page_end=None,
            text=abstract,
        )
        session.add(section)
        await session.flush()
        drafts = chunk_text(abstract, size=context.settings.chunk_size)
        vectors = await context.embeddings.embed_documents(drafts)
        for draft, vector in zip(drafts, vectors, strict=True):
            session.add(
                Chunk(
                    paper_id=paper.id,
                    section_id=section.id,
                    page_start=None,
                    page_end=None,
                    text=draft,
                    embedding=vector,
                    embedding_model=context.embeddings.model_name,
                )
            )
        paper.access_status = "abstract_only"
        job.status = "done"
        job.error = reason
        await session.commit()
    except Exception as exc:
        await session.rollback()
        job = await session.get(IngestionJob, job_id)
        if job is not None:
            job.status = "failed"
            job.error = f"{reason}; abstract fallback failed: {exc}"
            await session.commit()


async def _background_ingest(
    job_id: str,
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    acquisition: AcquisitionService,
    embeddings: EmbeddingProvider,
    llm: LLMProvider,
) -> None:
    try:
        parsed = uuid.UUID(job_id)
    except ValueError:
        return
    try:
        async with factory() as session:
            job = await session.get(IngestionJob, parsed)
            if job is None or job.paper_id is None:
                return
            paper = await session.get(Paper, job.paper_id)
            if paper is None:
                return
            lock = _lock_for(paper.id)
            async with lock:
                if await has_chunks(session, paper.id):
                    if job.status != "done":
                        job.status = "done"
                        await session.commit()
                    return
                context = ServiceContext(
                    session=session,
                    settings=settings,
                    acquisition=acquisition,
                    embeddings=embeddings,
                    llm=llm,
                    user=None,
                    session_factory=factory,
                )
                await _run_ingestion(context, paper, job)
    except Exception as exc:  # keep the job row truthful for retries
        logger.exception("Ingestion worker failed for job %s", job_id)
        try:
            async with factory() as session:
                job = await session.get(IngestionJob, parsed)
                if job is not None and job.status != "done":
                    job.status = "failed"
                    job.error = f"Ingestion worker failed: {exc}"
                    await session.commit()
        except Exception:
            return


async def run_ingestion_job(job_id: str) -> None:
    """Background entry point used by external queues and tests."""
    await _background_ingest(
        job_id,
        get_session_factory(),
        get_settings(),
        get_shared_acquisition(),
        get_shared_embeddings(),
        get_shared_llm(),
    )


async def requeue_unfinished_jobs(
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    settings: Settings | None = None,
    acquisition: AcquisitionService | None = None,
    embeddings: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> int:
    """Re-queue ingestion jobs left in queued or running state after a restart."""
    factory = session_factory or get_session_factory()
    active_settings = settings or get_settings()
    active_acquisition = acquisition or get_shared_acquisition()
    active_embeddings = embeddings or get_shared_embeddings()
    active_llm = llm or get_shared_llm()

    requeued = 0
    seen_papers: set[uuid.UUID] = set()
    async with factory() as session:
        rows = (
            await session.scalars(
                select(IngestionJob)
                .where(IngestionJob.status.in_(("queued", "running")))
                .order_by(IngestionJob.created_at.asc())
            )
        ).all()
        if not rows:
            return 0
        context = ServiceContext(
            session=session,
            settings=active_settings,
            acquisition=active_acquisition,
            embeddings=active_embeddings,
            llm=active_llm,
            user=None,
            session_factory=factory,
        )
        for job in rows:
            if job.paper_id is None:
                continue
            paper = await session.get(Paper, job.paper_id)
            if paper is None:
                continue
            if await has_chunks(session, paper.id):
                job.status = "done"
                continue
            if paper.id in seen_papers:
                continue
            existing = _BACKGROUND_TASKS.get(paper.id)
            if existing is not None and not existing.done():
                seen_papers.add(paper.id)
                continue
            if job.status == "running":
                job.status = "queued"
            seen_papers.add(paper.id)
            _schedule_ingestion(context, paper, job)
            requeued += 1
        await session.commit()
    return requeued
