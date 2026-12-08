from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db import get_session_factory
from app.envelope import error, ok, partial
from app.errors import AppError, IngestionPendingError, InvalidInputError
from app.intelligence.ask import ask_paper as ask_paper_service
from app.intelligence.citations import find_citations as find_citations_service
from app.intelligence.compare import compare_papers as compare_papers_service
from app.intelligence.equations import explain_equation as explain_equation_service
from app.intelligence.extraction import (
    extract_methodology as extract_methodology_service,
)
from app.intelligence.extraction import extract_results as extract_results_service
from app.intelligence.extraction import summarize_paper as summarize_paper_service
from app.intelligence.future_scope import extract_future_scope as extract_future_scope_service
from app.intelligence.gaps import find_research_gaps as find_research_gaps_service
from app.intelligence.implementations import find_implementation as find_implementation_service
from app.intelligence.project import analyse_project as analyse_project_service
from app.intelligence.suggestions import suggest_improvements as suggest_improvements_service
from app.models.db import User
from app.models.schemas import (
    CitationDirection,
    Envelope,
    IngestPendingData,
    ProjectAnalysis,
    SearchData,
    WarningMessage,
)
from app.services.auth import get_user_by_token
from app.services.context import ServiceContext, build_context
from app.services.library import list_library
from app.services.papers import (
    get_paper as get_paper_service,
)
from app.services.papers import (
    get_paper_any_identifier,
    list_sections,
    paper_out,
)
from app.services.papers import (
    search_papers as search_papers_service,
)
from app.services.presentation import (
    answer_envelope,
    compare_envelope,
    extraction_envelope,
    source_ref,
    sources_for,
)

logger = logging.getLogger(__name__)

_REQUEST_TOKEN: ContextVar[str | None] = ContextVar("mcp_request_token", default=None)


def set_request_token(token: str | None) -> Token[str | None]:
    return _REQUEST_TOKEN.set(token)


def reset_request_token(token_handle: Token[str | None]) -> None:
    _REQUEST_TOKEN.reset(token_handle)


class MCPService:
    """Thin adapter shared by MCP tools and resources.

    Every call resolves the bearer token through the same hashed lookup as the
    REST API and then calls the service layer. No business logic lives here.
    """

    def __init__(
        self,
        *,
        token: str | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
    ) -> None:
        self.token = token if token is not None else get_settings().researchbridge_api_token
        self.session_factory = session_factory

    @asynccontextmanager
    async def _context(self) -> AsyncIterator[tuple[ServiceContext, User]]:
        factory = self.session_factory or get_session_factory()
        active_token = _REQUEST_TOKEN.get()
        if active_token is None:
            active_token = self.token
        async with factory() as session:
            try:
                user = await get_user_by_token(session, active_token)
                context = build_context(
                    session,
                    user=user,
                    session_factory=factory,
                )
                yield context, user
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def _call(
        self,
        operation: Callable[[ServiceContext, User], Awaitable[Envelope]],
    ) -> Envelope:
        try:
            async with self._context() as (context, user):
                return await operation(context, user)
        except IngestionPendingError as exc:
            pending = IngestPendingData(
                paper_id=exc.paper_id,
                job_id=exc.job_id,
                retry_after_seconds=exc.retry_after_seconds,
                retry_hint=(
                    f"Retry the same tool after {exc.retry_after_seconds}s; job_id={exc.job_id}"
                ),
            )
            return partial(
                pending,
                warnings=[WarningMessage(code="INGESTION_PENDING", message=exc.message)],
            )
        except AppError as exc:
            return error(exc.code, exc.message)
        except Exception:
            logger.exception("MCP operation failed")
            return error("INTERNAL_ERROR", "An unexpected server error occurred")

    async def search_papers(
        self,
        *,
        query: str,
        limit: int = 10,
        year_from: int | None = None,
        sources: list[str] | None = None,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            results, warnings, papers = await search_papers_service(
                context,
                query=query,
                limit=limit,
                year_from=year_from,
                sources=sources,
            )
            return ok(
                SearchData(query=query, results=results),
                sources=sources_for(papers),
                warnings=warnings,
            )

        return await self._call(operation)

    async def get_paper(self, paper_id: str) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_any_identifier(context, paper_id, user=user)
            return ok(paper_out(paper), sources=[source_ref(paper)])

        return await self._call(operation)

    async def read_paper(self, paper_id: str, sections: list[str] | None = None) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            section_rows = await list_sections(context.session, paper, user)
            if sections:
                section_rows = [section for section in section_rows if section.name in sections]
            return ok(
                {"paper_id": str(paper.id), "sections": section_rows},
                sources=[source_ref(paper)],
            )

        return await self._call(operation)

    async def summarize_paper(self, paper_id: str, mode: str = "skim") -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await summarize_paper_service(context, paper_id, mode=mode)
            return extraction_envelope(
                paper,
                outcome.data,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def extract_methodology(self, paper_id: str) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await extract_methodology_service(context, paper_id)
            return extraction_envelope(
                paper,
                outcome.data,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def extract_results(self, paper_id: str) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await extract_results_service(context, paper_id)
            return extraction_envelope(
                paper,
                outcome.data,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def extract_future_scope(
        self,
        paper_id: str,
        include_limitations: bool = True,
    ) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await extract_future_scope_service(
                context,
                paper_id,
                include_limitations=include_limitations,
            )
            return extraction_envelope(
                paper,
                outcome.data,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def analyse_project(
        self,
        summary: str,
        files: list[str] | None = None,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            outcome = await analyse_project_service(
                context,
                summary=summary,
                files=files,
            )
            return ok(outcome.data, warnings=outcome.warnings)

        return await self._call(operation)

    async def suggest_improvements(
        self,
        project_context: ProjectAnalysis | dict[str, Any],
        paper_ids: list[str],
        max_items: int = 5,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            try:
                project = (
                    project_context
                    if isinstance(project_context, ProjectAnalysis)
                    else ProjectAnalysis.model_validate(project_context)
                )
            except Exception as exc:
                raise InvalidInputError(f"Invalid project_context: {exc}") from exc
            outcome = await suggest_improvements_service(
                context,
                project,
                paper_ids,
                max_items=max_items,
            )
            builder = partial if outcome.dropped else ok
            return builder(
                outcome.data,
                sources=sources_for(outcome.papers),
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def find_citations(
        self,
        paper_id: str,
        direction: CitationDirection = "both",
        limit: int = 20,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            outcome = await find_citations_service(
                context,
                paper_id,
                direction=direction,
                limit=limit,
            )
            return ok(
                outcome.data,
                sources=[source_ref(outcome.paper)],
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def find_implementation(
        self,
        paper_id: str,
        limit: int = 5,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            outcome = await find_implementation_service(
                context,
                paper_id,
                limit=limit,
            )
            return ok(
                outcome.data,
                sources=[source_ref(outcome.paper)],
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def explain_equation(
        self,
        paper_id: str,
        equation: str,
    ) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await explain_equation_service(
                context,
                paper_id,
                equation=equation,
            )
            builder = partial if outcome.dropped else ok
            return builder(
                outcome.data,
                sources=[source_ref(paper)],
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def find_research_gaps(
        self,
        paper_ids: list[str] | None = None,
        topic: str | None = None,
        max_items: int = 10,
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            outcome = await find_research_gaps_service(
                context,
                paper_ids=paper_ids,
                topic=topic,
                max_items=max_items,
            )
            return ok(
                outcome.data,
                sources=sources_for(outcome.papers),
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def ask_paper(
        self,
        paper_id: str,
        question: str,
        sections: list[str] | None = None,
    ) -> Envelope:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await ask_paper_service(
                context,
                paper_id,
                question=question,
                sections=sections,
            )
            return answer_envelope(
                paper,
                outcome.data,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def compare_papers(
        self, paper_ids: list[str], aspects: list[str] | None = None
    ) -> Envelope:
        async def operation(context: ServiceContext, _: User) -> Envelope:
            outcome = await compare_papers_service(context, paper_ids, aspects=aspects)
            return compare_envelope(
                outcome.data,
                papers=outcome.papers,
                pending=outcome.pending,
                dropped=outcome.dropped,
                warnings=outcome.warnings,
            )

        return await self._call(operation)

    async def library_resource(self) -> str:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            rows = await list_library(context.session, user)
            items = [
                {
                    "paper": paper_out(paper).model_dump(mode="json"),
                    "saved_from": item.saved_from,
                    "notes": item.notes,
                    "saved_at": item.saved_at.isoformat(),
                }
                for item, paper in rows
            ]
            return ok(
                {"items": items},
                sources=sources_for([paper for _, paper in rows]),
            )

        return (await self._call(operation)).model_dump_json()

    async def paper_resource(self, paper_id: str) -> str:
        async def operation(context: ServiceContext, user: User) -> Envelope:
            paper = await get_paper_service(context.session, paper_id, user=user)
            outcome = await summarize_paper_service(context, paper_id)
            return ok(
                {
                    "paper": paper_out(paper).model_dump(mode="json"),
                    "summary": outcome.data.model_dump(mode="json"),
                },
                sources=[source_ref(paper)],
                warnings=outcome.warnings,
            )

        return (await self._call(operation)).model_dump_json()
