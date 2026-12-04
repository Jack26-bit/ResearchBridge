from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.acquisition.arxiv import ArxivClient
from app.acquisition.base import (
    BaseSourceClient,
    PaperCandidate,
    merge_license,
    normalize_arxiv_id,
    normalize_doi,
    normalize_title,
)
from app.acquisition.cache import TTLCache
from app.acquisition.crossref import CrossrefClient
from app.acquisition.openalex import OpenAlexClient
from app.acquisition.semantic_scholar import SemanticScholarClient
from app.config import Settings, get_settings
from app.errors import InvalidInputError, NotFoundError
from app.models.schemas import WarningMessage

DOI_IN_URL_RE = re.compile(r"(10\.\d{4,9}/[^\s?#]+)", re.IGNORECASE)
ARXIV_IN_URL_RE = re.compile(
    r"arxiv\.org/(?:abs|pdf)/([^/?#]+?)(?:\.pdf)?(?:[?#]|$)", re.IGNORECASE
)
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".lan")
MAX_PDF_REDIRECTS = 5


async def _validate_public_pdf_url(url: str) -> None:
    """Reject PDF URLs that could reach loopback, private or metadata services."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise InvalidInputError("PDF URL must use http or https")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise InvalidInputError("PDF URL must include a host")
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise InvalidInputError("PDF URL host is not allowed")

    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        try:
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
        except ValueError as exc:
            raise InvalidInputError("PDF URL port is invalid") from exc
        try:
            infos = await asyncio.wait_for(
                asyncio.get_running_loop().run_in_executor(
                    None,
                    socket.getaddrinfo,
                    host,
                    port,
                    0,
                    socket.SOCK_STREAM,
                ),
                timeout=5.0,
            )
        except (OSError, TimeoutError) as exc:
            raise InvalidInputError("PDF URL host could not be resolved") from exc
        addresses = {info[4][0] for info in infos}
    else:
        addresses = {str(literal)}

    for value in addresses:
        try:
            address = ipaddress.ip_address(value.split("%", 1)[0])
        except ValueError as exc:
            raise InvalidInputError("PDF URL host could not be resolved") from exc
        if not address.is_global:
            raise InvalidInputError("PDF URL resolves to a non-public address")


@dataclass
class SearchOutcome:
    results: list[PaperCandidate]
    warnings: list[WarningMessage] = field(default_factory=list)


class AcquisitionService:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        clients: dict[str, BaseSourceClient] | None = None,
        cache: TTLCache | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._owns_http = http_client is None
        self.http = http_client or httpx.AsyncClient(
            timeout=self.settings.http_timeout_seconds,
            headers={"User-Agent": self.settings.user_agent},
            follow_redirects=True,
        )
        self.clients = clients if clients is not None else {
            "arxiv": ArxivClient(settings=self.settings, http_client=self.http),
            "openalex": OpenAlexClient(settings=self.settings, http_client=self.http),
            "semanticscholar": SemanticScholarClient(settings=self.settings, http_client=self.http),
            "crossref": CrossrefClient(settings=self.settings, http_client=self.http),
        }
        self.cache = cache or TTLCache()

    async def close(self) -> None:
        for client in self.clients.values():
            await client.close()
        if self._owns_http:
            await self.http.aclose()

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        year_from: int | None = None,
        sources: list[str] | None = None,
    ) -> SearchOutcome:
        query = query.strip()
        if not query:
            raise InvalidInputError("query must not be empty")
        selected = sources or self.settings.default_search_sources
        unknown = [source for source in selected if source not in self.clients]
        if unknown:
            raise InvalidInputError(f"Unknown sources: {', '.join(unknown)}")
        if not 1 <= limit <= 50:
            raise InvalidInputError("limit must be between 1 and 50")

        cache_key = f"search:{query}:{limit}:{year_from}:{','.join(sorted(selected))}"
        cached = await self.cache.get(cache_key)
        if cached is not None:
            return cached

        tasks = [
            self.clients[source].search(query, limit=limit, year_from=year_from)
            for source in selected
        ]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        warnings: list[WarningMessage] = []
        candidates: list[PaperCandidate] = []
        failed_sources: list[str] = []
        for source, outcome in zip(selected, outcomes, strict=True):
            if isinstance(outcome, Exception):
                failed_sources.append(source)
                warnings.append(
                    WarningMessage(
                        code="SOURCE_UNAVAILABLE",
                        message=f"{source} did not return results: {outcome}",
                    )
                )
                continue
            candidates.extend(outcome)

        # Semantic Scholar is frequently rate limited. If it failed and no
        # other selected source returned a candidate, retry through a source
        # that was not part of this query so the query does not become empty.
        if "semanticscholar" in failed_sources and not candidates:
            fallback = next(
                (
                    name
                    for name in ("openalex", "arxiv", "crossref")
                    if name in self.clients and name not in failed_sources
                ),
                None,
            )
            if fallback is not None:
                try:
                    fallback_results = await self.clients[fallback].search(
                        query,
                        limit=limit,
                        year_from=year_from,
                    )
                except Exception as exc:
                    warnings.append(
                        WarningMessage(
                            code="SOURCE_FALLBACK_FAILED",
                            message=f"{fallback} fallback also failed: {exc}",
                        )
                    )
                else:
                    candidates.extend(fallback_results)
                    warnings.append(
                        WarningMessage(
                            code="SOURCE_FALLBACK",
                            message=(
                                "semanticscholar was unavailable; "
                                f"used {fallback} as a fallback source."
                            ),
                        )
                    )

        merged = self._dedupe(candidates)[:limit]
        result = SearchOutcome(results=merged, warnings=warnings)
        await self.cache.set(cache_key, result)
        return result

    async def resolve_url(self, url: str) -> PaperCandidate:
        arxiv_match = ARXIV_IN_URL_RE.search(url)
        if arxiv_match:
            paper = await self.get_by_arxiv(arxiv_match.group(1))
            if paper:
                return paper
        doi_match = DOI_IN_URL_RE.search(url)
        if doi_match:
            return await self.get_by_doi(doi_match.group(1).rstrip(".,;"))
        raise InvalidInputError("URL does not contain a supported arXiv id or DOI")

    async def get_by_arxiv(self, identifier: str) -> PaperCandidate:
        arxiv_id = normalize_arxiv_id(identifier)
        if not arxiv_id:
            raise InvalidInputError("Invalid arXiv id")
        cache_key = f"arxiv:{arxiv_id}"
        cached = await self.cache.get(cache_key)
        if cached is not None:
            return cached
        candidate = await self.clients["arxiv"].get_by_id(arxiv_id)
        if candidate is None:
            raise NotFoundError(f"arXiv paper {arxiv_id} was not found")
        await self.cache.set(cache_key, candidate)
        return candidate

    async def get_by_doi(self, identifier: str) -> PaperCandidate:
        doi = normalize_doi(identifier)
        if not doi:
            raise InvalidInputError("Invalid DOI")
        cache_key = f"doi:{doi}"
        cached = await self.cache.get(cache_key)
        if cached is not None:
            return cached

        order = ("crossref", "openalex", "semanticscholar")
        last_error: Exception | None = None
        for source in order:
            try:
                candidate = await self.clients[source].get_by_id(doi)
            except Exception as exc:  # source failure falls through to the next source
                last_error = exc
                continue
            if candidate is not None:
                await self.cache.set(cache_key, candidate)
                return candidate
        if last_error is not None:
            raise NotFoundError(f"DOI {doi} was not found in available sources")
        raise NotFoundError(f"DOI {doi} was not found")

    async def download_pdf(self, candidate: PaperCandidate) -> bytes:
        if candidate.access_status != "full_text":
            raise NotFoundError("No open-access PDF is available for this paper")
        if not candidate.pdf_url:
            raise NotFoundError("No PDF URL is available for this paper")

        url = candidate.pdf_url
        for _ in range(MAX_PDF_REDIRECTS + 1):
            await _validate_public_pdf_url(url)
            async with self.http.stream("GET", url, follow_redirects=False) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise InvalidInputError("PDF redirect did not include a location")
                    url = urljoin(url, location)
                    continue

                response.raise_for_status()
                declared = response.headers.get("content-length")
                if (
                    declared
                    and declared.isdigit()
                    and int(declared) > self.settings.max_upload_bytes
                ):
                    raise InvalidInputError("PDF exceeds the maximum allowed size")

                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > self.settings.max_upload_bytes:
                        raise InvalidInputError("PDF exceeds the maximum allowed size")
                if not content.startswith(b"%PDF"):
                    raise InvalidInputError("Downloaded content is not a PDF")
                return bytes(content)

        raise InvalidInputError("PDF URL redirected too many times")

    def _dedupe(self, candidates: list[PaperCandidate]) -> list[PaperCandidate]:
        merged: list[PaperCandidate] = []
        index_by_key: dict[str, int] = {}
        for candidate in candidates:
            keys = self._keys(candidate)
            existing_index = next((index_by_key[key] for key in keys if key in index_by_key), None)
            if existing_index is None:
                merged.append(candidate)
                for key in keys:
                    index_by_key[key] = len(merged) - 1
                continue
            merged[existing_index] = self._merge(merged[existing_index], candidate)
            for key in self._keys(merged[existing_index]):
                index_by_key[key] = existing_index
        return merged

    def _keys(self, candidate: PaperCandidate) -> list[str]:
        keys = []
        if candidate.doi:
            keys.append(f"doi:{candidate.doi}")
        if candidate.arxiv_id:
            keys.append(f"arxiv:{candidate.arxiv_id}")
        keys.append(f"title:{normalize_title(candidate.title)}:{candidate.year or ''}")
        return keys

    def _merge(self, base: PaperCandidate, other: PaperCandidate) -> PaperCandidate:
        base.title = max((base.title, other.title), key=len)
        if len(other.authors) > len(base.authors):
            base.authors = other.authors
        base.year = base.year or other.year
        base.venue = base.venue or other.venue
        if len(other.abstract or "") > len(base.abstract or ""):
            base.abstract = other.abstract
        base.doi = base.doi or other.doi
        base.arxiv_id = base.arxiv_id or other.arxiv_id
        base.url = base.url or other.url
        base.pdf_url = base.pdf_url or other.pdf_url
        base.license = merge_license(base.license, other.license)
        if base.access_status != "full_text" and other.access_status == "full_text":
            base.access_status = "full_text"
        return base


def parse_identifier(value: str) -> dict[str, Any]:
    """Parse a DOI, arXiv id or URL into lookup kwargs for the service."""
    text = value.strip()
    arxiv_id = normalize_arxiv_id(text)
    if arxiv_id:
        return {"arxiv_id": arxiv_id}
    doi = normalize_doi(text)
    if doi:
        return {"doi": doi}
    arxiv_match = ARXIV_IN_URL_RE.search(text)
    if arxiv_match:
        return {"url": text}
    doi_match = DOI_IN_URL_RE.search(text)
    if doi_match:
        return {"doi": doi_match.group(1).rstrip(".,;")}
    return {"url": text}
