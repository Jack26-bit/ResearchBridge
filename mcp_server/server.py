"""ResearchBridge MCP server.

Tools are thin adapters over the same services as the REST API. Every result
is the common envelope, including evidence objects and not_reported fields.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import get_settings
from app.db import get_session_factory
from app.envelope import error as error_envelope
from app.errors import UnauthorizedError
from app.models.schemas import Envelope
from app.services.auth import get_user_by_token
from mcp_server.service import MCPService, reset_request_token, set_request_token

INSTRUCTIONS = """ResearchBridge finds papers, indexes open-access PDFs and answers
questions with verified evidence. Use search_papers first; pass the returned
paper_id to read_paper, summarize_paper, extract_methodology, extract_results,
extract_future_scope, ask_paper and compare_papers. Use find_citations for
references or citing papers, find_implementation for repositories actually
linked from the paper, explain_equation for a cited equation and symbol table,
and find_research_gaps to aggregate future-scope gaps across papers or a topic.
Use analyse_project on a project summary plus explicitly allowed files, then
suggest_improvements to link paper future-scope statements to project facts.
Never invent citations or repositories: when a field is not_reported, say so.
Responses use status ok, partial or error."""


def build_server(service: MCPService) -> MCPServer:
    mcp = MCPServer(
        name="researchbridge",
        version="0.1.0",
        instructions=INSTRUCTIONS,
    )

    @mcp.tool(
        description=(
            "Search arXiv, OpenAlex, Semantic Scholar and Crossref for papers. "
            "Returns ranked results with paper_id, title, authors, year, venue, "
            "abstract snippet and link. Use paper_id with the other tools."
        )
    )
    async def search_papers(
        query: str,
        limit: int = 10,
        year_from: int | None = None,
        sources: list[str] | None = None,
    ) -> Envelope:
        return await service.search_papers(
            query=query,
            limit=limit,
            year_from=year_from,
            sources=sources,
        )

    @mcp.tool(
        description=(
            "Get metadata and access status for one paper by paper_id, DOI, "
            "arXiv id or URL. Resolves the identifier from academic sources if "
            "the paper is not cached locally."
        )
    )
    async def get_paper(paper_id: str) -> Envelope:
        return await service.get_paper(paper_id)

    @mcp.tool(
        description=(
            "Read indexed section text with page references. Optionally pass a "
            "list of section names from the fixed taxonomy (abstract, "
            "introduction, related_work, method, experiments, results, "
            "discussion, limitations, conclusion, future_work, references, "
            "appendix, other)."
        )
    )
    async def read_paper(paper_id: str, sections: list[str] | None = None) -> Envelope:
        return await service.read_paper(paper_id, sections)

    @mcp.tool(
        description=(
            "Summarize one paper. mode is skim, understand or reproduce. "
            "Every field is {status, value, evidence}; missing facts are "
            "not_reported with no evidence."
        )
    )
    async def summarize_paper(
        paper_id: str,
        mode: Literal["skim", "understand", "reproduce"] = "skim",
    ) -> Envelope:
        return await service.summarize_paper(paper_id, mode)

    @mcp.tool(
        description=(
            "Extract algorithms, architecture, hyperparameters and training "
            "setup with verified evidence."
        )
    )
    async def extract_methodology(paper_id: str) -> Envelope:
        return await service.extract_methodology(paper_id)

    @mcp.tool(
        description=(
            "Extract datasets, metrics, reported values and baselines with "
            "verified evidence. Numbers are copied verbatim from the paper."
        )
    )
    async def extract_results(paper_id: str) -> Envelope:
        return await service.extract_results(paper_id)

    @mcp.tool(
        description=(
            "Extract future work, limitations and open problems with verified "
            "evidence. Explicit future work is high confidence; limitation-derived "
            "items are medium or low. Set include_limitations=false for explicit "
            "future work only."
        )
    )
    async def extract_future_scope(
        paper_id: str,
        include_limitations: bool = True,
    ) -> Envelope:
        return await service.extract_future_scope(paper_id, include_limitations)

    @mcp.tool(
        description=(
            "Analyse a project from a summary and an optional list of files the user "
            "explicitly allows. Returns stack, task type, existing methods, apparent "
            "gaps, and exactly which files were read or skipped. Never reads .env, "
            "key files, credentials or secret-like paths."
        )
    )
    async def analyse_project(
        summary: str,
        files: list[str] | None = None,
    ) -> Envelope:
        return await service.analyse_project(summary, files)

    @mcp.tool(
        description=(
            "Suggest project improvements from paper future-scope items. Pass the "
            "project_context returned by analyse_project and 1-10 paper_ids. Every "
            "suggestion links a verified paper passage and a project fact, and "
            "separates the authors' statement from the suggestion."
        )
    )
    async def suggest_improvements(
        project_context: dict[str, Any],
        paper_ids: list[str],
        max_items: int = 5,
    ) -> Envelope:
        return await service.suggest_improvements(
            project_context,
            paper_ids,
            max_items,
        )

    @mcp.tool(
        description=(
            "List references or citing papers for one paper. direction is "
            "references, citing or both. Uses OpenAlex and Semantic Scholar; if a "
            "source is unavailable the envelope carries a warning. Returns "
            "citation metadata only, never invented papers."
        )
    )
    async def find_citations(
        paper_id: str,
        direction: Literal["references", "citing", "both"] = "both",
        limit: int = 20,
    ) -> Envelope:
        return await service.find_citations(paper_id, direction, limit)

    @mcp.tool(
        description=(
            "Find repositories linked from the paper, its source pages or Papers "
            "with Code. Returns repository URL, owner, framework, stars and licence. "
            "Never guesses a repository; returns NO_IMPLEMENTATION when none is linked."
        )
    )
    async def find_implementation(paper_id: str, limit: int = 5) -> Envelope:
        return await service.find_implementation(paper_id, limit)

    @mcp.tool(
        description=(
            "Explain an equation from one paper in plain language with a symbol "
            "table. Pass the equation text or label. Definitions come only from the "
            "surrounding indexed text; symbols undefined in the paper are marked "
            "defined_in_paper=false."
        )
    )
    async def explain_equation(paper_id: str, equation: str) -> Envelope:
        return await service.explain_equation(paper_id, equation)

    @mcp.tool(
        description=(
            "Find research gaps across several papers or a topic. Pass paper_ids "
            "or topic. Aggregates verified future work, limitations and open "
            "problems; every gap includes paper evidence and a provenance tag."
        )
    )
    async def find_research_gaps(
        paper_ids: list[str] | None = None,
        topic: str | None = None,
        max_items: int = 10,
    ) -> Envelope:
        return await service.find_research_gaps(paper_ids, topic, max_items)

    @mcp.tool(
        description=(
            "Ask a question about one paper and get a cited answer. Optionally "
            "restrict retrieval to section names. Returns not_reported when the "
            "paper does not answer the question. Abstract-only papers include a "
            "warning."
        )
    )
    async def ask_paper(
        paper_id: str,
        question: str,
        sections: list[str] | None = None,
    ) -> Envelope:
        return await service.ask_paper(paper_id, question, sections)

    @mcp.tool(
        description=(
            "Compare 2 to 6 papers by aspect. Default aspects are architecture, "
            "dataset, metrics, results and limitations. Each cell is "
            "{status, value, evidence} or not_reported."
        )
    )
    async def compare_papers(
        paper_ids: list[str],
        aspects: list[str] | None = None,
    ) -> Envelope:
        return await service.compare_papers(paper_ids, aspects)

    @mcp.resource(
        "library://papers",
        name="Saved papers",
        description="The current user's saved papers with metadata.",
        mime_type="application/json",
    )
    async def library_resource() -> str:
        return await service.library_resource()

    @mcp.resource(
        "paper://{paper_id}",
        name="Paper metadata and summary",
        description="Metadata and a structured summary for one paper.",
        mime_type="application/json",
    )
    async def paper_resource(paper_id: str) -> str:
        return await service.paper_resource(paper_id)

    @mcp.prompt(description="Plan a literature review for a topic using ResearchBridge tools.")
    def literature_review(topic: str) -> str:
        return (
            f"Plan a literature review on: {topic}. Use search_papers with "
            "several query phrasings, then compare_papers on the most relevant "
            "2-6 papers. For each claim, cite paper_id and the evidence excerpt. "
            "Mark anything the papers do not state as not_reported."
        )

    @mcp.prompt(description="Turn one indexed paper into an implementation plan.")
    def implement_from_paper(paper_id: str) -> str:
        return (
            f"Use get_paper, read_paper, summarize_paper, extract_methodology "
            f"and extract_results for paper_id {paper_id}. Produce an "
            "implementation plan. Every step must be grounded in a cited "
            "passage; call out missing details as not_reported instead of "
            "filling them in."
        )

    @mcp.prompt(description="Improve a project using evidence from saved papers.")
    def improve_my_project(project_context: str) -> str:
        return (
            "Use analyse_project with the project summary below and only files the "
            "user explicitly allows. Then select 2-6 relevant papers with "
            "search_papers or the library://papers resource, call "
            "extract_future_scope on each, and call suggest_improvements with the "
            "returned project_context. Every suggestion must link a verified paper "
            "passage and a project fact. Keep the authors' statement separate from "
            "your suggestion, and never read .env files, keys or secrets.\n\n"
            f"Project context:\n{project_context}"
        )

    return mcp


def _extract_bearer_token(scope: Scope) -> str | None:
    for raw_name, raw_value in scope.get("headers", ()):
        if raw_name.lower() == b"authorization":
            value = raw_value.decode("latin-1").strip()
            scheme, _, token = value.partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                return token.strip()
    return None


class BearerAuthMiddleware:
    """Authenticate Streamable HTTP MCP requests using the same hashed-token lookup."""

    def __init__(self, app: ASGIApp, service: MCPService) -> None:
        self.app = app
        self.service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        token = _extract_bearer_token(scope)
        factory = self.service.session_factory or get_session_factory()
        try:
            async with factory() as session:
                await get_user_by_token(session, token)
        except UnauthorizedError as exc:
            payload = error_envelope(exc.code, exc.message).model_dump(mode="json")
            response = JSONResponse(status_code=exc.http_status, content=payload)
            await response(scope, receive, send)
            return

        handle = set_request_token(token)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_request_token(handle)


def build_http_app(
    service: MCPService | None = None,
    *,
    path: str = "/mcp",
    host: str = "127.0.0.1",
) -> ASGIApp:
    active_service = service or MCPService(token="")
    server = build_server(active_service)
    starlette_app = server.streamable_http_app(
        streamable_http_path=path,
        stateless_http=True,
        host=host,
    )
    starlette_app.add_middleware(BearerAuthMiddleware, service=active_service)
    return starlette_app


def main() -> None:
    parser = argparse.ArgumentParser(description="ResearchBridge MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="MCP transport: stdio (default) or streamable http",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host")
    parser.add_argument("--port", type=int, default=8001, help="HTTP bind port")
    parser.add_argument("--path", default="/mcp", help="Streamable HTTP path")
    args = parser.parse_args()

    if args.transport == "http":
        import uvicorn

        uvicorn.run(
            build_http_app(MCPService(token=""), path=args.path, host=args.host),
            host=args.host,
            port=args.port,
        )
        return

    settings = get_settings()
    if not settings.researchbridge_api_token:
        print(
            "RESEARCHBRIDGE_API_TOKEN is not set. Run "
            "python -m app.scripts.seed_demo and put the printed token in the "
            "environment before starting the MCP server.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    server = build_server(MCPService(token=settings.researchbridge_api_token))
    server.run(transport="stdio")


mcp = build_server(MCPService())


if __name__ == "__main__":
    main()
