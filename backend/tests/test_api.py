from __future__ import annotations

import uuid

import pytest

from app.acquisition.base import PaperCandidate
from app.acquisition.service import SearchOutcome
from app.config import Settings
from app.llm.extractive import ExtractiveProvider
from app.models.db import Chunk, IngestionJob, Paper, Section
from app.processing.chunking import chunk_text
from app.processing.embeddings import HashEmbeddingProvider
from app.services.auth import create_user_with_token
from app.services.context import build_context


class FakeAcquisition:
    def __init__(self) -> None:
        self.candidate = PaperCandidate(
            source="arxiv",
            title="Attention Is All You Need",
            authors=[{"name": "Ashish Vaswani"}, {"name": "Noam Shazeer"}],
            year=2017,
            venue="NeurIPS",
            abstract="We propose the Transformer.",
            doi="10.48550/arxiv.1706.03762",
            arxiv_id="1706.03762",
            url="https://arxiv.org/abs/1706.03762",
            pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
            access_status="full_text",
        )

    async def search(self, query: str, *, limit: int = 10, year_from=None, sources=None):
        return SearchOutcome(results=[self.candidate])

    async def get_by_arxiv(self, identifier: str):
        return self.candidate

    async def get_by_doi(self, identifier: str):
        return self.candidate

    async def resolve_url(self, url: str):
        return self.candidate

    async def download_pdf(self, candidate):
        return b"%PDF-1.4"

    async def close(self):
        return None


@pytest.fixture
def fake_providers(monkeypatch):
    from app.services import context as context_module

    acquisition = FakeAcquisition()
    embeddings = HashEmbeddingProvider(384)
    monkeypatch.setattr(context_module, "_acquisition", acquisition)
    monkeypatch.setattr(context_module, "_embeddings", embeddings)
    monkeypatch.setattr(context_module, "_llm", ExtractiveProvider())
    return acquisition


async def create_indexed_paper(
    session,
    *,
    title: str = "Attention Is All You Need",
    sections: dict[str, str] | None = None,
    access_status: str = "full_text",
) -> Paper:
    embeddings = HashEmbeddingProvider(384)
    paper = Paper(
        title=title,
        authors=[{"name": "Test Author"}],
        year=2017,
        source="arxiv",
        access_status=access_status,
        url="https://arxiv.org/abs/1706.03762",
    )
    session.add(paper)
    await session.flush()
    values = sections or {
        "abstract": (
            "We propose the Transformer, a new architecture based on attention. "
            "The Transformer achieves 28.4 BLEU on WMT 2014 English-to-German."
        ),
        "method": (
            "The Transformer uses an encoder-decoder architecture with six layers. "
            "We use the Adam optimizer with a learning rate of 0.0001."
        ),
        "results": (
            "The model achieves 28.4 BLEU and improves over the previous best "
            "result by more than 2 BLEU."
        ),
    }
    for ordinal, (name, text) in enumerate(values.items(), start=1):
        section = Section(
            paper_id=paper.id,
            name=name,
            ordinal=ordinal,
            page_start=ordinal,
            page_end=ordinal,
            text=text,
        )
        session.add(section)
        await session.flush()
        for draft in chunk_text(text, size=600, overlap=100):
            session.add(
                Chunk(
                    paper_id=paper.id,
                    section_id=section.id,
                    page_start=ordinal,
                    page_end=ordinal,
                    text=draft,
                    embedding=await embeddings.embed_query(draft),
                    embedding_model=embeddings.model_name,
                )
            )
    await session.commit()
    await session.refresh(paper)
    return paper


@pytest.mark.asyncio
async def test_search_requires_auth(client):
    response = await client.get("/v1/papers/search", params={"query": "attention"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_search_returns_envelope_and_persists_paper(auth_client, fake_providers):
    response = await auth_client.get("/v1/papers/search", params={"query": "attention", "limit": 5})
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["error"] is None
    assert payload["data"]["results"][0]["title"] == "Attention Is All You Need"
    assert payload["sources"][0]["paper_id"] == payload["data"]["results"][0]["paper_id"]


@pytest.mark.asyncio
async def test_upload_schedules_background_ingestion(auth_client, fake_providers, monkeypatch):
    from app.services import ingestion as ingestion_module

    scheduled: list[tuple[str, str]] = []

    def fake_schedule(_context, paper, job):
        scheduled.append((str(paper.id), str(job.id)))

    monkeypatch.setattr(ingestion_module, "_schedule_ingestion", fake_schedule)
    response = await auth_client.post(
        "/v1/papers/upload",
        files={"file": ("demo.pdf", b"%PDF-1.4\n", "application/pdf")},
        data={"title": "Demo Upload"},
    )
    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "partial"
    assert payload["data"]["paper"]["title"] == "Demo Upload"
    assert scheduled
    assert scheduled[0][0] == payload["data"]["paper_id"]
    assert scheduled[0][1] == payload["data"]["job_id"]


@pytest.mark.asyncio
async def test_resolve_and_library_round_trip(auth_client, fake_providers):
    resolved = await auth_client.post("/v1/papers/resolve", json={"arxiv_id": "1706.03762"})
    assert resolved.status_code == 200
    paper = resolved.json()["data"]
    paper_id = paper["id"]
    assert paper["pdf_url"].endswith("1706.03762.pdf")

    saved = await auth_client.post(
        "/v1/library",
        json={"paper_id": paper_id, "saved_from": "mcp", "notes": "demo"},
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["notes"] == "demo"

    listing = await auth_client.get("/v1/library")
    assert listing.status_code == 200
    items = listing.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["paper"]["id"] == paper_id

    removed = await auth_client.delete(f"/v1/library/{paper_id}")
    assert removed.status_code == 200
    assert removed.json()["data"]["removed"] is True

    empty = await auth_client.get("/v1/library")
    assert empty.json()["data"]["items"] == []


@pytest.mark.asyncio
async def test_summary_endpoint_returns_field_shape(auth_client, db_session, fake_providers):
    paper = await create_indexed_paper(db_session)
    response = await auth_client.get(f"/v1/papers/{paper.id}/summary")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    fields = payload["data"]["fields"]
    assert {field["name"] for field in fields} == {
        "problem",
        "method",
        "dataset",
        "metrics",
        "results",
        "limitations",
    }
    for field in fields:
        assert field["status"] in {"found", "not_reported"}
        if field["status"] == "found":
            assert field["value"]
            assert field["evidence"]


@pytest.mark.asyncio
async def test_ask_endpoint_returns_cited_answer(auth_client, db_session, fake_providers):
    paper = await create_indexed_paper(db_session)
    response = await auth_client.post(
        f"/v1/papers/{paper.id}/ask",
        json={
            "question": "What optimizer and learning rate were used?",
            "sections": ["method"],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["data"]["status"] == "found"
    assert payload["data"]["evidence"][0]["section"] == "method"
    assert payload["data"]["evidence"][0]["provenance"] == "published"


@pytest.mark.asyncio
async def test_compare_endpoint_returns_matrix(auth_client, db_session, fake_providers):
    first = await create_indexed_paper(db_session)
    second = await create_indexed_paper(
        db_session,
        title="BERT",
        sections={
            "abstract": (
                "We introduce BERT, a bidirectional Transformer model. BERT obtains "
                "state-of-the-art results on eleven tasks."
            ),
            "method": (
                "BERT uses a multi-layer bidirectional Transformer encoder and is "
                "pre-trained with masked language modelling."
            ),
            "results": ("BERT achieves 80.5 percent accuracy on GLUE and 93.2 F1 on SQuAD."),
        },
    )
    response = await auth_client.post(
        "/v1/compare", json={"paper_ids": [str(first.id), str(second.id)]}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "partial"}
    assert payload["data"]["papers"] == [str(first.id), str(second.id)]
    assert payload["data"]["summary"]
    assert len(payload["sources"]) == 2


@pytest.mark.asyncio
async def test_job_endpoint_returns_status(auth_client, db_session):
    paper = await create_indexed_paper(db_session)
    job = IngestionJob(paper_id=paper.id, status="done")
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)

    response = await auth_client.get(f"/v1/jobs/{job.id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["data"]["id"] == str(job.id)
    assert payload["data"]["status"] == "done"
    assert payload["sources"][0]["paper_id"] == str(paper.id)


@pytest.mark.asyncio
async def test_paper_detail_hides_another_users_upload(auth_client, db_session, fake_providers):
    paper = Paper(
        title="Private Upload",
        authors=[{"name": "Someone"}],
        source="upload",
        access_status="upload",
        owner_id=uuid.uuid4(),
    )
    db_session.add(paper)
    await db_session.commit()
    await db_session.refresh(paper)

    response = await auth_client.get(f"/v1/papers/{paper.id}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.asyncio
async def test_private_upload_is_not_resolved_or_searched_by_another_user(
    auth_client, db_session, fake_providers
):
    other = await create_user_with_token(
        db_session,
        email="other@researchbridge.local",
        token="other-user-token",
    )
    private = Paper(
        title="Private Attention",
        authors=[{"name": "Other User"}],
        doi=fake_providers.candidate.doi,
        arxiv_id=fake_providers.candidate.arxiv_id,
        source="upload",
        access_status="upload",
        owner_id=other.id,
    )
    db_session.add(private)
    await db_session.commit()
    await db_session.refresh(private)

    original = auth_client.headers["Authorization"]
    auth_client.headers["Authorization"] = "Bearer other-user-token"
    owner_view = await auth_client.get(f"/v1/papers/{private.id}")
    assert owner_view.status_code == 200
    assert owner_view.json()["data"]["title"] == "Private Attention"

    auth_client.headers["Authorization"] = original
    hidden = await auth_client.get(f"/v1/papers/{private.id}")
    assert hidden.status_code == 404
    assert "Private Attention" not in hidden.text

    resolved = await auth_client.post(
        "/v1/papers/resolve",
        json={"doi": fake_providers.candidate.doi},
    )
    assert resolved.status_code == 404
    assert resolved.json()["error"]["code"] == "NOT_FOUND"
    assert "Private Attention" not in resolved.text

    searched = await auth_client.get(
        "/v1/papers/search", params={"query": "attention", "limit": 5}
    )
    assert searched.status_code == 200
    payload = searched.json()
    assert payload["data"]["results"] == []
    assert payload["sources"] == []
    assert any(warning["code"] == "PAPER_UNAVAILABLE" for warning in payload["warnings"])
    assert "Private Attention" not in searched.text


@pytest.mark.asyncio
async def test_ingestion_ignores_closed_pdf_metadata(db_session, fake_providers):
    from app.services.ingestion import _resolve_pdf_url

    closed = Paper(
        title="Closed Metadata",
        authors=[{"name": "Someone"}],
        source="crossref",
        access_status="abstract_only",
        pdf_url="https://publisher.example/closed.pdf",
    )
    db_session.add(closed)
    await db_session.commit()
    await db_session.refresh(closed)

    context = build_context(db_session, user=None)
    assert await _resolve_pdf_url(context, closed) is None

    open_paper = Paper(
        title="Open Metadata",
        authors=[{"name": "Someone"}],
        source="arxiv",
        access_status="full_text",
        pdf_url="https://arxiv.org/pdf/1706.03762.pdf",
    )
    db_session.add(open_paper)
    await db_session.commit()
    await db_session.refresh(open_paper)
    assert await _resolve_pdf_url(context, open_paper) == open_paper.pdf_url


def test_settings_defaults_are_documented_values():
    settings = Settings()
    assert settings.embedding_dimension == 384
    assert settings.ingestion_wait_seconds == 60
    assert settings.embedding_model == "sentence-transformers/all-MiniLM-L6-v2"


@pytest.mark.asyncio
async def test_future_scope_endpoint_returns_verified_items(
    auth_client, db_session, fake_providers
):
    paper = await create_indexed_paper(
        db_session,
        sections={
            "abstract": (
                "We propose the Transformer, a new architecture based on attention. "
                "The Transformer achieves 28.4 BLEU on WMT 2014 English-to-German."
            ),
            "method": (
                "The Transformer uses an encoder-decoder architecture with six layers. "
                "We use the Adam optimizer with a learning rate of 0.0001."
            ),
            "results": (
                "The model achieves 28.4 BLEU and improves over the previous best "
                "result by more than 2 BLEU."
            ),
            "limitations": (
                "A limitation of this work is the quadratic cost of self-attention "
                "for very long sequences. Future work should address efficient "
                "attention for long sequences."
            ),
        },
    )
    response = await auth_client.get(f"/v1/papers/{paper.id}/future-scope")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "partial"}
    items = payload["data"]["items"]
    assert items
    assert all(item["evidence"] for item in items)
    assert all(item["provenance"] == "published" for item in items)
    assert all(
        item["type"] in {"explicit_future_work", "limitation", "open_problem"} for item in items
    )


@pytest.mark.asyncio
async def test_project_analyse_endpoint_reads_only_allowed_files(
    auth_client, fake_providers, tmp_path, monkeypatch
):
    from app.services import context as context_module

    monkeypatch.setattr(
        context_module,
        "get_settings",
        lambda: Settings(project_root=tmp_path),
    )
    source = tmp_path / "train.py"
    source.write_text(
        "import torch\nprint('satellite image classification')\n",
        encoding="utf-8",
    )
    secret = tmp_path / ".env"
    secret.write_text("GEMINI_API_KEY=super-secret-value\n", encoding="utf-8")

    response = await auth_client.post(
        "/v1/projects/analyse",
        json={
            "summary": "A small satellite image classification project.",
            "files": [str(source), str(secret)],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    data = payload["data"]
    assert data["task_type"] == "image classification"
    assert [item["path"] for item in data["files_read"]] == [str(source)]
    assert [item["path"] for item in data["files_skipped"]] == [str(secret)]
    assert data["provenance"] == "ai_suggested"
    codes = {warning["code"] for warning in payload["warnings"]}
    assert "SECRET_FILE_BLOCKED" in codes
    assert "super-secret-value" not in response.text


@pytest.mark.asyncio
async def test_project_suggestions_endpoint_separates_statement_from_suggestion(
    auth_client, db_session, fake_providers
):
    paper = await create_indexed_paper(
        db_session,
        sections={
            "abstract": ("We propose the Transformer, a new architecture based on attention."),
            "method": "The Transformer uses an encoder-decoder architecture with six layers.",
            "results": "The model achieves 28.4 BLEU.",
            "limitations": ("Future work should address efficient attention for long sequences."),
        },
    )
    analyse = await auth_client.post(
        "/v1/projects/analyse",
        json={"summary": "A small satellite image classification project."},
    )
    project_context = analyse.json()["data"]

    response = await auth_client.post(
        "/v1/projects/suggestions",
        json={"project_context": project_context, "paper_ids": [str(paper.id)]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "partial"}
    suggestions = payload["data"]["suggestions"]
    assert suggestions
    first = suggestions[0]
    assert first["provenance"] == "ai_suggested"
    assert first["authors_statement"]
    assert first["future_scope"]["evidence"]
    assert first["project_fact"]
    assert first["related_papers"][0]["paper_id"] == str(paper.id)
