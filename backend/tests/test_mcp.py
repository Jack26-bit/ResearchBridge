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
        "ask_paper",
        "compare_papers",
    } <= names
    assert "analyse_project" not in names
    assert "suggest_improvements" not in names
    assert "extract_future_scope" not in names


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
