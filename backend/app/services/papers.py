from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.acquisition.base import (
    PaperCandidate,
    merge_license,
    normalize_arxiv_id,
    normalize_doi,
)
from app.acquisition.service import parse_identifier
from app.errors import InvalidInputError, NotFoundError
from app.models.db import IngestionJob, Paper, Section, User
from app.models.schemas import (
    PaperOut,
    ResolveRequest,
    SearchResult,
    SectionOut,
    SourceRef,
    WarningMessage,
)
from app.services.context import ServiceContext


def paper_out(paper: Paper) -> PaperOut:
    return PaperOut(
        id=str(paper.id),
        doi=paper.doi,
        arxiv_id=paper.arxiv_id,
        title=paper.title,
        authors=paper.authors,
        year=paper.year,
        venue=paper.venue,
        abstract=paper.abstract,
        source=paper.source,
        license=paper.license,
        access_status=paper.access_status,
        url=paper.url,
        pdf_url=paper.pdf_url,
    )


def source_ref(paper: Paper) -> SourceRef:
    return SourceRef(paper_id=str(paper.id), title=paper.title, url=paper.url)


def _merge_candidate(
    paper: Paper,
    candidate: PaperCandidate,
    *,
    allow_doi: bool = True,
    allow_arxiv: bool = True,
) -> None:
    if len(candidate.title) > len(paper.title) and paper.source == candidate.source:
        paper.title = candidate.title
    if len(candidate.authors) > len(paper.authors):
        paper.authors = candidate.authors
    paper.year = paper.year or candidate.year
    paper.venue = paper.venue or candidate.venue
    if len(candidate.abstract or "") > len(paper.abstract or ""):
        paper.abstract = candidate.abstract
    if allow_doi:
        paper.doi = paper.doi or candidate.doi
    if allow_arxiv:
        paper.arxiv_id = paper.arxiv_id or candidate.arxiv_id
    paper.url = paper.url or candidate.url
    paper.pdf_url = paper.pdf_url or candidate.pdf_url
    paper.license = merge_license(paper.license, candidate.license)
    if paper.access_status == "abstract_only" and candidate.access_status == "full_text":
        paper.access_status = "full_text"


def _owner_filter(user: User | None):
    """Restrict a paper query to public rows plus the caller's own uploads."""
    if user is None:
        return Paper.owner_id.is_(None)
    return or_(Paper.owner_id.is_(None), Paper.owner_id == user.id)


async def upsert_candidate(
    session: AsyncSession,
    candidate: PaperCandidate,
    *,
    user: User | None = None,
) -> Paper | None:
    """Return the accessible paper for a candidate, or None when it is shadowed.

    DOI and arXiv identifiers are globally unique in the schema. If another
    user's private upload already owns the identifier, creating a public
    duplicate would violate that constraint and returning the private row would
    leak it. The caller gets None and can decide how to report the gap.
    """
    owner_filter = _owner_filter(user)
    paper = None
    if candidate.doi:
        paper = await session.scalar(select(Paper).where(Paper.doi == candidate.doi, owner_filter))
    if paper is None and candidate.arxiv_id:
        paper = await session.scalar(
            select(Paper).where(Paper.arxiv_id == candidate.arxiv_id, owner_filter)
        )
    if paper is None:
        paper = await session.scalar(
            select(Paper).where(
                func.lower(Paper.title) == candidate.title.lower(),
                Paper.year == candidate.year,
                owner_filter,
            )
        )

    if paper is None:
        blocked = False
        if candidate.doi:
            blocked = (
                await session.scalar(select(Paper.id).where(Paper.doi == candidate.doi))
                is not None
            )
        if not blocked and candidate.arxiv_id:
            blocked = (
                await session.scalar(select(Paper.id).where(Paper.arxiv_id == candidate.arxiv_id))
                is not None
            )
        if blocked:
            return None

        paper = Paper(
            title=candidate.title,
            authors=candidate.authors or [{"name": "Unknown"}],
            year=candidate.year,
            venue=candidate.venue,
            abstract=candidate.abstract,
            source=candidate.source,
            license=candidate.license,
            access_status=candidate.access_status,
            url=candidate.url,
            pdf_url=candidate.pdf_url,
            doi=candidate.doi,
            arxiv_id=candidate.arxiv_id,
            owner_id=None,
        )
        session.add(paper)
        await session.commit()
        await session.refresh(paper)
        return paper

    allow_doi = True
    allow_arxiv = True
    if candidate.doi and candidate.doi != paper.doi:
        allow_doi = (
            await session.scalar(select(Paper.id).where(Paper.doi == candidate.doi)) is None
        )
    if candidate.arxiv_id and candidate.arxiv_id != paper.arxiv_id:
        allow_arxiv = (
            await session.scalar(select(Paper.id).where(Paper.arxiv_id == candidate.arxiv_id))
            is None
        )
    _merge_candidate(paper, candidate, allow_doi=allow_doi, allow_arxiv=allow_arxiv)
    await session.commit()
    await session.refresh(paper)
    return paper


def ensure_paper_access(paper: Paper, user: User | None) -> None:
    if paper.owner_id is not None and (user is None or paper.owner_id != user.id):
        raise NotFoundError("Paper not found")


async def get_paper(session: AsyncSession, paper_id: str, *, user: User | None = None) -> Paper:
    try:
        parsed = uuid.UUID(paper_id)
    except ValueError as exc:
        raise InvalidInputError("paper_id must be a UUID") from exc
    paper = await session.get(Paper, parsed)
    if paper is None:
        raise NotFoundError(f"Paper {paper_id} was not found")
    ensure_paper_access(paper, user)
    return paper


async def find_paper_by_identifier(
    session: AsyncSession,
    *,
    doi: str | None = None,
    arxiv_id: str | None = None,
    user: User | None = None,
) -> Paper | None:
    owner_filter = _owner_filter(user)
    if doi:
        normalized = normalize_doi(doi)
        if not normalized:
            raise InvalidInputError("Invalid DOI")
        paper = await session.scalar(
            select(Paper).where(Paper.doi == normalized, owner_filter)
        )
        if paper:
            return paper
    if arxiv_id:
        normalized_arxiv = normalize_arxiv_id(arxiv_id)
        if not normalized_arxiv:
            raise InvalidInputError("Invalid arXiv id")
        paper = await session.scalar(
            select(Paper).where(Paper.arxiv_id == normalized_arxiv, owner_filter)
        )
        if paper:
            return paper
    return None


async def search_papers(
    context: ServiceContext,
    *,
    query: str,
    limit: int = 10,
    year_from: int | None = None,
    sources: list[str] | None = None,
) -> tuple[list[SearchResult], list[WarningMessage], list[Paper]]:
    outcome = await context.acquisition.search(
        query, limit=limit, year_from=year_from, sources=sources
    )
    papers: list[Paper] = []
    results: list[SearchResult] = []
    warnings = list(outcome.warnings)
    for candidate in outcome.results:
        paper = await upsert_candidate(context.session, candidate, user=context.user)
        if paper is None:
            warnings.append(
                WarningMessage(
                    code="PAPER_UNAVAILABLE",
                    message=(
                        "A search result could not be added because its identifier "
                        "is already in use."
                    ),
                )
            )
            continue
        papers.append(paper)
        results.append(
            SearchResult(
                paper_id=str(paper.id),
                title=paper.title,
                authors=[author.get("name", "") for author in paper.authors],
                year=paper.year,
                venue=paper.venue,
                abstract_snippet=(paper.abstract[:320] if paper.abstract else None),
                link=paper.url,
                source=paper.source,
                doi=paper.doi,
                arxiv_id=paper.arxiv_id,
            )
        )
    return results, warnings, papers


async def get_paper_any_identifier(
    context: ServiceContext, identifier: str, *, user: User | None = None
) -> Paper:
    """Look up a local paper by UUID, DOI, arXiv id or URL.

    Metadata is resolved from the academic sources only when the paper is not
    already in the local database.
    """
    try:
        return await get_paper(context.session, identifier, user=user)
    except InvalidInputError:
        pass
    arxiv_id = normalize_arxiv_id(identifier)
    if arxiv_id:
        existing = await find_paper_by_identifier(context.session, arxiv_id=arxiv_id, user=user)
        if existing is not None:
            return existing
    doi = normalize_doi(identifier)
    if doi:
        existing = await find_paper_by_identifier(context.session, doi=doi, user=user)
        if existing is not None:
            return existing
    return await resolve_paper(context, ResolveRequest(url=identifier))


async def resolve_paper(context: ServiceContext, request: ResolveRequest) -> Paper:
    if request.arxiv_id:
        candidate = await context.acquisition.get_by_arxiv(request.arxiv_id)
    elif request.doi:
        candidate = await context.acquisition.get_by_doi(request.doi)
    elif request.url:
        parsed = parse_identifier(request.url)
        if "arxiv_id" in parsed:
            candidate = await context.acquisition.get_by_arxiv(parsed["arxiv_id"])
        elif "doi" in parsed:
            candidate = await context.acquisition.get_by_doi(parsed["doi"])
        else:
            candidate = await context.acquisition.resolve_url(request.url)
    else:
        raise InvalidInputError("Provide url, doi or arxiv_id")
    paper = await upsert_candidate(context.session, candidate, user=context.user)
    if paper is None:
        raise NotFoundError("Paper is not available")
    return paper


def _authors_from_text(value: str | None) -> list[dict[str, str]]:
    if not value:
        return []
    return [{"name": part.strip()} for part in re.split(r";|,|\band\b", value) if part.strip()]


async def create_upload(
    context: ServiceContext,
    *,
    filename: str | None,
    content: bytes,
    title: str | None = None,
    authors: str | None = None,
    year: int | None = None,
    doi: str | None = None,
    arxiv_id: str | None = None,
) -> tuple[Paper, IngestionJob, list[WarningMessage]]:
    if context.user is None:
        raise InvalidInputError("An authenticated user is required for uploads")
    if len(content) > context.settings.max_upload_bytes:
        raise InvalidInputError("PDF exceeds the maximum allowed size")
    if not content.startswith(b"%PDF"):
        raise InvalidInputError("Uploaded file is not a PDF")

    normalized_doi = normalize_doi(doi) if doi else None
    normalized_arxiv = normalize_arxiv_id(arxiv_id) if arxiv_id else None
    if normalized_doi:
        existing = await context.session.scalar(select(Paper).where(Paper.doi == normalized_doi))
        if existing is not None:
            raise InvalidInputError("A paper with this DOI already exists")
    if normalized_arxiv:
        existing = await context.session.scalar(
            select(Paper).where(Paper.arxiv_id == normalized_arxiv)
        )
        if existing is not None:
            raise InvalidInputError("A paper with this arXiv id already exists")

    warnings: list[WarningMessage] = []
    clean_title = (title or "").strip()
    if not clean_title:
        stem = Path(filename or "").stem
        clean_title = stem.replace("_", " ").replace("-", " ").strip() or "Untitled upload"
        warnings.append(
            WarningMessage(
                code="TITLE_FROM_FILENAME",
                message="No title was supplied; the filename stem was used as the title.",
            )
        )
    paper = Paper(
        title=clean_title,
        authors=_authors_from_text(authors) or [{"name": "Unknown"}],
        year=year,
        venue=None,
        abstract=None,
        source="upload",
        license="user_uploaded",
        access_status="upload",
        url=None,
        doi=normalized_doi,
        arxiv_id=normalized_arxiv,
        owner_id=context.user.id,
    )
    context.session.add(paper)
    await context.session.flush()
    context.settings.pdf_dir.mkdir(parents=True, exist_ok=True)
    (context.settings.pdf_dir / f"{paper.id}.pdf").write_bytes(content)
    job = IngestionJob(paper_id=paper.id, status="queued")
    context.session.add(job)
    await context.session.commit()
    await context.session.refresh(paper)
    await context.session.refresh(job)
    return paper, job, warnings


async def list_sections(
    session: AsyncSession, paper: Paper, user: User | None = None
) -> list[SectionOut]:
    ensure_paper_access(paper, user)
    sections = (
        await session.scalars(
            select(Section).where(Section.paper_id == paper.id).order_by(Section.ordinal)
        )
    ).all()
    return [
        SectionOut(
            id=str(section.id),
            name=section.name,
            ordinal=section.ordinal,
            page_start=section.page_start,
            page_end=section.page_end,
            text=section.text,
        )
        for section in sections
    ]


async def get_job(session: AsyncSession, job_id: str) -> IngestionJob:
    try:
        parsed = uuid.UUID(job_id)
    except ValueError as exc:
        raise InvalidInputError("job_id must be a UUID") from exc
    job = await session.get(IngestionJob, parsed)
    if job is None:
        raise NotFoundError(f"Job {job_id} was not found")
    return job
