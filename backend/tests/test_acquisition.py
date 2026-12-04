from __future__ import annotations

import httpx
import pytest

from app.acquisition.arxiv import ArxivClient
from app.acquisition.base import (
    ARXIV_LICENSE_LABEL,
    PaperCandidate,
    is_open_license,
    normalize_arxiv_id,
    normalize_doi,
)
from app.acquisition.crossref import CrossrefClient
from app.acquisition.openalex import OpenAlexClient, reconstruct_abstract
from app.acquisition.semantic_scholar import SemanticScholarClient
from app.acquisition.service import AcquisitionService
from app.config import Settings
from app.errors import InvalidInputError, NotFoundError, RateLimitedError

ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v5</id>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All You Need</title>
    <summary>We propose the Transformer, a new architecture.</summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
    <link href="http://arxiv.org/abs/1706.03762v5" rel="alternate" type="text/html"/>
    <link title="pdf" href="http://arxiv.org/pdf/1706.03762v5"
          rel="related" type="application/pdf"/>
  </entry>
</feed>
"""

OPENALEX_JSON = {
    "results": [
        {
            "id": "https://openalex.org/W2963403868",
            "doi": "https://doi.org/10.48550/arXiv.1706.03762",
            "display_name": "Attention Is All You Need",
            "publication_year": 2017,
            "authorships": [{"author": {"display_name": "Ashish Vaswani"}}],
            "primary_location": {
                "landing_page_url": "https://arxiv.org/abs/1706.03762",
                "pdf_url": None,
                "license": None,
                "source": {"display_name": "arXiv"},
            },
            "best_oa_location": {
                "pdf_url": "https://arxiv.org/pdf/1706.03762.pdf",
                "license": "cc-by",
            },
            "abstract_inverted_index": {"We": [0], "propose": [1], "a": [2], "model": [3]},
        }
    ]
}

S2_JSON = {
    "data": [
        {
            "paperId": "abc",
            "externalIds": {"ArXiv": "1706.03762", "DOI": "10.48550/arXiv.1706.03762"},
            "title": "Attention Is All You Need",
            "abstract": "A model.",
            "year": 2017,
            "venue": "NeurIPS",
            "authors": [{"name": "Ashish Vaswani"}],
            "openAccessPdf": {"url": "https://arxiv.org/pdf/1706.03762.pdf"},
            "url": "https://www.semanticscholar.org/paper/abc",
        }
    ]
}

CROSSREF_JSON = {
    "message": {
        "items": [
            {
                "title": ["Attention Is All You Need"],
                "author": [{"given": "Ashish", "family": "Vaswani"}],
                "DOI": "10.48550/arXiv.1706.03762",
                "container-title": ["NeurIPS"],
                "issued": {"date-parts": [[2017]]},
                "abstract": "<jats:p>We propose the Transformer.</jats:p>",
                "URL": "https://doi.org/10.48550/arXiv.1706.03762",
                "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
                "link": [],
            }
        ]
    }
}


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_normalize_identifiers():
    assert normalize_arxiv_id("https://arxiv.org/abs/1706.03762v5") == "1706.03762"
    assert normalize_arxiv_id("arXiv:1706.03762") == "1706.03762"
    assert normalize_arxiv_id("https://arxiv.org/pdf/1706.03762.pdf") == "1706.03762"
    assert normalize_doi("https://doi.org/10.1000/ABC") == "10.1000/abc"
    assert normalize_doi("not a doi") is None


def test_openalex_abstract_reconstruction():
    assert reconstruct_abstract({"world": [1], "hello": [0], "again": [2]}) == "hello world again"


@pytest.mark.asyncio
async def test_arxiv_client_parses_metadata():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert "export.arxiv.org" in str(request.url)
        return httpx.Response(200, text=ARXIV_XML)

    http = make_client(handler)
    client = ArxivClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("attention", limit=5)
    assert len(results) == 1
    paper = results[0]
    assert paper.title == "Attention Is All You Need"
    assert paper.arxiv_id == "1706.03762"
    assert paper.year == 2017
    assert paper.pdf_url.endswith("1706.03762v5")
    assert paper.access_status == "full_text"
    assert paper.license == ARXIV_LICENSE_LABEL
    assert paper.authors[0]["name"] == "Ashish Vaswani"
    await http.aclose()


@pytest.mark.asyncio
async def test_openalex_client_parses_metadata():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=OPENALEX_JSON)

    http = make_client(handler)
    client = OpenAlexClient(settings=Settings(), http_client=http)
    results = await client.search("attention", limit=5)
    paper = results[0]
    assert paper.doi == "10.48550/arxiv.1706.03762".lower()
    assert paper.arxiv_id == "1706.03762"
    assert paper.abstract == "We propose a model"
    assert paper.access_status == "full_text"
    await http.aclose()


@pytest.mark.asyncio
async def test_semantic_scholar_client_parses_metadata():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=S2_JSON)

    http = make_client(handler)
    client = SemanticScholarClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("attention", limit=5)
    paper = results[0]
    assert paper.arxiv_id == "1706.03762"
    assert paper.venue == "NeurIPS"
    assert paper.pdf_url.endswith(".pdf")
    await http.aclose()


@pytest.mark.asyncio
async def test_crossref_client_parses_metadata_and_strips_jats():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=CROSSREF_JSON)

    http = make_client(handler)
    client = CrossrefClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("attention", limit=5)
    paper = results[0]
    assert paper.abstract == "We propose the Transformer."
    assert paper.authors == [{"name": "Ashish Vaswani"}]
    assert paper.access_status == "abstract_only"
    await http.aclose()


def test_open_license_detection():
    assert is_open_license("https://creativecommons.org/licenses/by/4.0/")
    assert is_open_license("cc-by-nc")
    assert is_open_license("public-domain")
    assert not is_open_license("https://www.elsevier.com/tdm")
    assert not is_open_license(None)


@pytest.mark.asyncio
async def test_crossref_does_not_treat_unlicensed_pdf_link_as_open_access():
    payload = {
        "message": {
            "items": [
                {
                    "title": ["Closed PDF"],
                    "DOI": "10.1000/closed",
                    "URL": "https://doi.org/10.1000/closed",
                    "license": [],
                    "link": [
                        {
                            "content-type": "application/pdf",
                            "URL": "https://publisher.example/closed.pdf",
                        }
                    ],
                }
            ]
        }
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    http = make_client(handler)
    client = CrossrefClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("closed", limit=5)
    paper = results[0]
    assert paper.pdf_url is None
    assert paper.access_status == "abstract_only"
    await http.aclose()


@pytest.mark.asyncio
async def test_crossref_uses_open_license_and_pdf_link():
    payload = {
        "message": {
            "items": [
                {
                    "title": ["Open PDF"],
                    "DOI": "10.1000/open",
                    "URL": "https://doi.org/10.1000/open",
                    "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
                    "link": [
                        {
                            "content-type": "application/pdf",
                            "URL": "https://publisher.example/open.pdf",
                        }
                    ],
                }
            ]
        }
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    http = make_client(handler)
    client = CrossrefClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("open", limit=5)
    paper = results[0]
    assert paper.pdf_url == "https://publisher.example/open.pdf"
    assert paper.license == "https://creativecommons.org/licenses/by/4.0/"
    assert paper.access_status == "full_text"
    await http.aclose()


@pytest.mark.asyncio
async def test_openalex_does_not_treat_closed_primary_pdf_as_open_access():
    payload = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "doi": "https://doi.org/10.1000/closed",
                "display_name": "Closed PDF",
                "publication_year": 2020,
                "authorships": [],
                "primary_location": {
                    "landing_page_url": "https://publisher.example/closed",
                    "pdf_url": "https://publisher.example/closed.pdf",
                    "is_oa": False,
                    "license": None,
                    "source": {"display_name": "Publisher"},
                },
                "best_oa_location": None,
                "abstract_inverted_index": None,
            }
        ]
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    http = make_client(handler)
    client = OpenAlexClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("closed", limit=5)
    paper = results[0]
    assert paper.pdf_url is None
    assert paper.access_status == "abstract_only"
    await http.aclose()


@pytest.mark.asyncio
async def test_openalex_uses_open_primary_location():
    payload = {
        "results": [
            {
                "id": "https://openalex.org/W2",
                "doi": "https://doi.org/10.1000/open",
                "display_name": "Open PDF",
                "publication_year": 2020,
                "authorships": [],
                "primary_location": {
                    "landing_page_url": "https://repository.example/open",
                    "pdf_url": "https://repository.example/open.pdf",
                    "is_oa": True,
                    "license": "cc-by",
                    "source": {"display_name": "Repository"},
                },
                "best_oa_location": None,
                "abstract_inverted_index": None,
            }
        ]
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    http = make_client(handler)
    client = OpenAlexClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("open", limit=5)
    paper = results[0]
    assert paper.pdf_url == "https://repository.example/open.pdf"
    assert paper.license == "cc-by"
    assert paper.access_status == "full_text"
    await http.aclose()


class FakeSource:
    def __init__(self, name: str, results: list[PaperCandidate]) -> None:
        self.name = name
        self.results = results

    async def search(self, query: str, *, limit: int = 10, year_from: int | None = None):
        return self.results

    async def get_by_id(self, identifier: str):
        return self.results[0] if self.results else None

    async def close(self) -> None:
        return None


@pytest.mark.asyncio
async def test_service_deduplicates_across_sources():
    first = PaperCandidate(
        source="arxiv",
        title="Attention Is All You Need",
        authors=[{"name": "A"}],
        year=2017,
        doi="10.48550/arxiv.1706.03762",
        arxiv_id="1706.03762",
        access_status="full_text",
    )
    second = PaperCandidate(
        source="openalex",
        title="Attention Is All You Need",
        authors=[{"name": "A"}, {"name": "B"}],
        year=2017,
        doi="10.48550/arxiv.1706.03762",
        abstract="long abstract",
        access_status="abstract_only",
    )
    http = make_client(lambda request: httpx.Response(200))
    service = AcquisitionService(
        clients={
            "arxiv": FakeSource("arxiv", [first]),
            "openalex": FakeSource("openalex", [second]),
        },
        http_client=http,
    )
    outcome = await service.search("attention", sources=["arxiv", "openalex"])
    assert len(outcome.results) == 1
    assert outcome.results[0].abstract == "long abstract"
    assert outcome.results[0].access_status == "full_text"
    await http.aclose()


@pytest.mark.asyncio
async def test_service_reports_source_failure_as_warning():
    class BrokenSource(FakeSource):
        async def search(self, query: str, *, limit: int = 10, year_from: int | None = None):
            raise RuntimeError("upstream down")

    http = make_client(lambda request: httpx.Response(200))
    service = AcquisitionService(clients={"arxiv": BrokenSource("arxiv", [])}, http_client=http)
    outcome = await service.search("x", sources=["arxiv"])
    assert outcome.results == []
    assert outcome.warnings[0].code == "SOURCE_UNAVAILABLE"
    await http.aclose()


def pdf_candidate(url: str, *, access_status: str = "full_text") -> PaperCandidate:
    return PaperCandidate(
        source="arxiv",
        title="PDF",
        pdf_url=url,
        access_status=access_status,
    )


@pytest.mark.asyncio
async def test_download_pdf_rejects_private_and_non_http_urls():
    async def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("the request must not reach the transport")

    http = make_client(handler)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    urls = [
        "file:///etc/passwd",
        "http://localhost/paper.pdf",
        "http://127.0.0.1/paper.pdf",
        "http://10.0.0.1/paper.pdf",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/paper.pdf",
    ]
    for url in urls:
        with pytest.raises(InvalidInputError):
            await service.download_pdf(pdf_candidate(url))
    await http.aclose()


@pytest.mark.asyncio
async def test_download_pdf_requires_open_access_status():
    http = make_client(lambda request: httpx.Response(200, content=b"%PDF-1.4"))
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    with pytest.raises(NotFoundError):
        await service.download_pdf(
            pdf_candidate("http://93.184.216.34/paper.pdf", access_status="abstract_only")
        )
    await http.aclose()


@pytest.mark.asyncio
async def test_download_pdf_returns_pdf_from_public_host():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://93.184.216.34/paper.pdf"
        return httpx.Response(200, content=b"%PDF-1.4\nbody")

    http = make_client(handler)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    content = await service.download_pdf(pdf_candidate("http://93.184.216.34/paper.pdf"))
    assert content.startswith(b"%PDF")
    await http.aclose()


@pytest.mark.asyncio
async def test_download_pdf_rejects_redirect_to_private_host():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret.pdf"})

    http = make_client(handler)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    with pytest.raises(InvalidInputError):
        await service.download_pdf(pdf_candidate("http://93.184.216.34/paper.pdf"))
    await http.aclose()


@pytest.mark.asyncio
async def test_download_pdf_follows_public_redirect():
    calls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx.Response(302, headers={"Location": "http://8.8.8.8/paper.pdf"})
        return httpx.Response(200, content=b"%PDF-1.4\nbody")

    http = make_client(handler)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    content = await service.download_pdf(pdf_candidate("http://93.184.216.34/paper.pdf"))
    assert content.startswith(b"%PDF")
    assert calls == [
        "http://93.184.216.34/paper.pdf",
        "http://8.8.8.8/paper.pdf",
    ]
    await http.aclose()


@pytest.mark.asyncio
async def test_download_pdf_rejects_oversized_or_non_pdf_content():
    async def oversized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-1.4" + b"x" * 2000)

    http = make_client(oversized)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    with pytest.raises(InvalidInputError):
        await service.download_pdf(pdf_candidate("http://93.184.216.34/paper.pdf"))
    await http.aclose()

    async def not_pdf(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>not a pdf</html>")

    http = make_client(not_pdf)
    service = AcquisitionService(
        settings=Settings(max_upload_bytes=1024),
        clients={"arxiv": FakeSource("arxiv", [])},
        http_client=http,
    )
    with pytest.raises(InvalidInputError):
        await service.download_pdf(pdf_candidate("http://93.184.216.34/paper.html"))
    await http.aclose()


@pytest.mark.asyncio
async def test_semantic_scholar_rate_limit_uses_fallback_source():
    class BrokenSource(FakeSource):
        async def search(self, query: str, *, limit: int = 10, year_from: int | None = None):
            raise RateLimitedError("semanticscholar rate limit reached")

    fallback_paper = PaperCandidate(
        source="openalex",
        title="Attention Is All You Need",
        authors=[{"name": "A"}],
        year=2017,
        arxiv_id="1706.03762",
        access_status="abstract_only",
    )
    http = make_client(lambda request: httpx.Response(200))
    service = AcquisitionService(
        clients={
            "semanticscholar": BrokenSource("semanticscholar", []),
            "openalex": FakeSource("openalex", [fallback_paper]),
        },
        http_client=http,
    )
    outcome = await service.search("attention", sources=["semanticscholar"])
    assert [paper.title for paper in outcome.results] == ["Attention Is All You Need"]
    codes = [warning.code for warning in outcome.warnings]
    assert "SOURCE_UNAVAILABLE" in codes
    assert "SOURCE_FALLBACK" in codes
    await http.aclose()


@pytest.mark.asyncio
async def test_acquisition_retries_429_and_respects_retry_after(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.acquisition.base.asyncio.sleep", fake_sleep)
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, text=ARXIV_XML)

    http = make_client(handler)
    client = ArxivClient(settings=Settings(retry_after_seconds=5), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("attention", limit=1)
    assert len(results) == 1
    assert calls == 2
    assert sleeps == [2.0]
    await http.aclose()


@pytest.mark.asyncio
async def test_acquisition_raises_rate_limited_after_429_retries(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.acquisition.base.asyncio.sleep", fake_sleep)
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "1"})

    http = make_client(handler)
    client = ArxivClient(settings=Settings(retry_after_seconds=5), http_client=http)
    client.min_interval_seconds = 0
    with pytest.raises(RateLimitedError):
        await client.search("attention")
    assert calls == 3
    assert sleeps == [1.0, 1.0]
    await http.aclose()


@pytest.mark.asyncio
async def test_acquisition_retries_5xx_with_exponential_backoff(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.acquisition.base.asyncio.sleep", fake_sleep)
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, text=ARXIV_XML)

    http = make_client(handler)
    client = ArxivClient(settings=Settings(), http_client=http)
    client.min_interval_seconds = 0
    results = await client.search("attention", limit=1)
    assert len(results) == 1
    assert calls == 2
    assert sleeps == [1.0]
    await http.aclose()
