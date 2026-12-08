from __future__ import annotations

import json

import pytest
from mcp_server.server import build_server
from mcp_server.service import MCPService
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.llm.extractive import ExtractiveProvider
from app.processing.embeddings import HashEmbeddingProvider

from .conftest import TEST_TOKEN
from .test_api import FakeAcquisition, create_indexed_paper


@pytest.fixture
def mcp_bundle(db_engine, test_user, monkeypatch):
    from app.services import context as context_module

    monkeypatch.setattr(context_module, "_acquisition", FakeAcquisition())
    monkeypatch.setattr(context_module, "_embeddings", HashEmbeddingProvider(384))
    monkeypatch.setattr(context_module, "_llm", ExtractiveProvider())
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    server = build_server(MCPService(token=TEST_TOKEN, session_factory=factory))
    return server, factory


@pytest.mark.asyncio
async def test_tool_catalog_has_p0_tools(mcp_bundle):
    server, _ = mcp_bundle
    tools = await server.list_tools()
    names = {tool.name for tool in tools}
    assert {
        "search_papers",
        "get_paper",
        "read_paper",
        "summarize_paper",
        "extract_methodology",
        "extract_results",
        "extract_future_scope",
        "analyse_project",
        "suggest_improvements",
        "ask_paper",
        "compare_papers",
    } <= names


@pytest.mark.asyncio
async def test_search_tool_returns_envelope(mcp_bundle):
    server, _ = mcp_bundle
    result = await server.call_tool("search_papers", {"query": "attention", "limit": 3})
    assert not result.is_error
    assert result.structured_content is not None
    payload = result.structured_content
    assert payload["status"] == "ok"
    assert payload["data"]["results"][0]["title"] == "Attention Is All You Need"
    assert payload["sources"]


@pytest.mark.asyncio
async def test_summarize_tool_returns_evidence(mcp_bundle, db_session):
    server, _ = mcp_bundle
    paper = await create_indexed_paper(db_session)
    result = await server.call_tool(
        "summarize_paper", {"paper_id": str(paper.id), "mode": "understand"}
    )
    payload = result.structured_content
    assert payload is not None
    assert payload["status"] == "ok"
    assert payload["data"]["mode"] == "understand"
    found = [field for field in payload["data"]["fields"] if field["status"] == "found"]
    assert found
    assert all(field["evidence"] for field in found)


@pytest.mark.asyncio
async def test_ask_tool_returns_not_reported_without_support(mcp_bundle, db_session):
    server, _ = mcp_bundle
    paper = await create_indexed_paper(db_session)
    result = await server.call_tool(
        "ask_paper",
        {
            "paper_id": str(paper.id),
            "question": "quantum entanglement experiments",
        },
    )
    payload = result.structured_content
    assert payload is not None
    assert payload["data"]["status"] == "not_reported"
    assert payload["data"]["value"] is None
    assert payload["data"]["evidence"] == []


@pytest.mark.asyncio
async def test_library_resource_is_envelope(mcp_bundle, db_session, test_user):
    from app.models.db import LibraryItem

    server, _ = mcp_bundle
    paper = await create_indexed_paper(db_session)
    db_session.add(LibraryItem(user_id=test_user.id, paper_id=paper.id, saved_from="mcp"))
    await db_session.commit()

    contents = await server.read_resource("library://papers")
    text = next(iter(contents)).content
    payload = json.loads(text)
    assert payload["status"] == "ok"
    assert payload["data"]["items"][0]["paper"]["id"] == str(paper.id)


@pytest.mark.asyncio
async def test_bad_token_returns_unauthorized_envelope(db_engine, test_user):
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    server = build_server(MCPService(token="wrong-token", session_factory=factory))
    result = await server.call_tool("search_papers", {"query": "attention"})
    payload = result.structured_content
    assert payload is not None
    assert payload["status"] == "error"
    assert payload["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_extract_future_scope_tool_returns_verified_items(mcp_bundle, db_session):
    server, _ = mcp_bundle
    paper = await create_indexed_paper(
        db_session,
        sections={
            "abstract": "We propose the Transformer, an attention architecture.",
            "method": "The Transformer uses six encoder and decoder layers.",
            "results": "The model achieves 28.4 BLEU.",
            "limitations": ("Future work should address efficient attention for long sequences."),
        },
    )
    result = await server.call_tool("extract_future_scope", {"paper_id": str(paper.id)})
    payload = result.structured_content
    assert payload is not None
    assert payload["status"] in {"ok", "partial"}
    items = payload["data"]["items"]
    assert items
    assert all(item["evidence"] for item in items)
    assert all(item["provenance"] == "published" for item in items)


@pytest.mark.asyncio
async def test_project_tools_link_suggestion_to_paper_and_fact(mcp_bundle, db_session):
    server, _ = mcp_bundle
    paper = await create_indexed_paper(
        db_session,
        sections={
            "abstract": "We propose the Transformer, an attention architecture.",
            "method": "The Transformer uses six encoder and decoder layers.",
            "results": "The model achieves 28.4 BLEU.",
            "limitations": ("Future work should address efficient attention for long sequences."),
        },
    )
    source = "demo/sample_project/README.md"
    analysed = await server.call_tool(
        "analyse_project",
        {
            "summary": "A small satellite image classification project.",
            "files": [source],
        },
    )
    analysed_payload = analysed.structured_content
    assert analysed_payload is not None
    assert analysed_payload["status"] == "ok"
    project_context = analysed_payload["data"]
    assert [item["path"] for item in project_context["files_read"]] == [source]

    result = await server.call_tool(
        "suggest_improvements",
        {
            "project_context": project_context,
            "paper_ids": [str(paper.id)],
        },
    )
    payload = result.structured_content
    assert payload is not None
    assert payload["status"] in {"ok", "partial"}
    suggestions = payload["data"]["suggestions"]
    assert suggestions
    first = suggestions[0]
    assert first["authors_statement"]
    assert first["future_scope"]["evidence"]
    assert first["project_fact"]
    assert first["provenance"] == "ai_suggested"


@pytest.mark.asyncio
async def test_suggest_improvements_tool_rejects_invalid_project_context(mcp_bundle, db_session):
    server, _ = mcp_bundle
    paper = await create_indexed_paper(db_session)
    result = await server.call_tool(
        "suggest_improvements",
        {"project_context": {}, "paper_ids": [str(paper.id)]},
    )
    payload = result.structured_content
    assert payload is not None
    assert payload["status"] == "error"
    assert payload["error"]["code"] == "INVALID_INPUT"


@pytest.mark.asyncio
async def test_streamable_http_requires_valid_bearer_token(db_engine, test_user, monkeypatch):
    import httpx
    from mcp_server.server import build_http_app

    from app.services import context as context_module

    monkeypatch.setattr(context_module, "_acquisition", FakeAcquisition())
    monkeypatch.setattr(context_module, "_embeddings", HashEmbeddingProvider(384))
    monkeypatch.setattr(context_module, "_llm", ExtractiveProvider())
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    http_app = build_http_app(MCPService(token="", session_factory=factory))

    async with http_app.router.lifespan_context(http_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http_app),
            base_url="http://127.0.0.1:8001",
        ) as client:
            unauth = await client.post(
                "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            )
            assert unauth.status_code == 401
            assert unauth.json()["error"]["code"] == "UNAUTHORIZED"

            bad = await client.post(
                "/mcp",
                headers={"Authorization": "Bearer wrong-token"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
            assert bad.status_code == 401
            assert bad.json()["error"]["code"] == "UNAUTHORIZED"

            init_resp = await client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {TEST_TOKEN}",
                    "Accept": "application/json, text/event-stream",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "pytest", "version": "0.1"},
                    },
                },
            )
            assert init_resp.status_code == 200
            assert "researchbridge" in init_resp.text


@pytest.mark.asyncio
async def test_requeue_unfinished_jobs_schedules_queued_and_running(
    db_engine, db_session, monkeypatch
):
    import asyncio

    from app.config import Settings
    from app.models.db import IngestionJob, Paper
    from app.services import ingestion as ingestion_module

    paper = Paper(
        source="arxiv",
        title="Attention Is All You Need",
        authors=[{"name": "Ashish Vaswani"}],
        abstract="We propose the Transformer.",
        access_status="abstract_only",
    )
    db_session.add(paper)
    await db_session.commit()
    await db_session.refresh(paper)

    job = IngestionJob(paper_id=paper.id, status="running")
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)

    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    requeued = await ingestion_module.requeue_unfinished_jobs(
        session_factory=factory,
        settings=Settings(),
        acquisition=FakeAcquisition(),
        embeddings=HashEmbeddingProvider(384),
        llm=ExtractiveProvider(),
    )
    assert requeued == 1

    task = ingestion_module._BACKGROUND_TASKS.get(paper.id)
    if task is not None:
        await asyncio.wait_for(task, timeout=10)

    await db_session.refresh(job)
    assert job.status == "done"
