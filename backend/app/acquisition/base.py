from __future__ import annotations

import asyncio
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.errors import RateLimitedError
from app.retry import backoff_seconds, retry_after_seconds

ARXIV_ID_RE = re.compile(r"^(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})$")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)


@dataclass
class PaperCandidate:
    source: str
    title: str
    authors: list[dict[str, str]] = field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    abstract: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    pdf_url: str | None = None
    license: str | None = None
    access_status: str = "abstract_only"

    def author_names(self) -> list[str]:
        return [author.get("name", "") for author in self.authors if author.get("name")]


def normalize_arxiv_id(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    text = re.sub(r"^arxiv:\s*", "", text, flags=re.IGNORECASE)
    text = text.replace("https://arxiv.org/abs/", "").replace("http://arxiv.org/abs/", "")
    text = text.replace("https://arxiv.org/pdf/", "").replace("http://arxiv.org/pdf/", "")
    text = text.split("?", 1)[0].split("#", 1)[0]
    if text.endswith(".pdf"):
        text = text[:-4]
    text = re.sub(r"v\d+$", "", text)
    return text if ARXIV_ID_RE.match(text) else None


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^doi:\s*", "", text, flags=re.IGNORECASE)
    text = text.strip().rstrip(".,;")
    return text.lower() if DOI_RE.match(text) else None


def normalize_title(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", value.lower())).strip()


ARXIV_LICENSE_LABEL = "arXiv terms (see article page)"

_OPEN_LICENSE_URL_PREFIXES = (
    "https://creativecommons.org/",
    "http://creativecommons.org/",
)
_OPEN_LICENSE_VALUES = {
    "cc0",
    "public-domain",
    "publisher-specific-oa",
    "other-oa",
    "implied-oa",
}


def is_open_license(value: str | None) -> bool:
    """Return True only for licences that explicitly permit open reuse.

    Crossref sometimes attaches a publisher TDM licence to a PDF link. Treating
    every PDF link as open access would download paywalled content, so callers
    must gate PDF downloads on this check.
    """
    if not value:
        return False
    text = value.strip().lower()
    if text.startswith(("cc-", "cc_")):
        return True
    if text in _OPEN_LICENSE_VALUES:
        return True
    return any(text.startswith(prefix) for prefix in _OPEN_LICENSE_URL_PREFIXES)


def merge_license(current: str | None, incoming: str | None) -> str | None:
    """Keep a specific licence when one source only knows the arXiv terms label."""
    if not incoming:
        return current
    if not current or current == ARXIV_LICENSE_LABEL:
        return incoming
    return current


class BaseSourceClient(ABC):
    name: str
    min_interval_seconds: float = 0.0

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._owns_client = http_client is None
        self.http = http_client or httpx.AsyncClient(
            timeout=self.settings.http_timeout_seconds,
            headers={"User-Agent": self.settings.user_agent},
            follow_redirects=True,
        )
        self._rate_lock = asyncio.Lock()
        self._last_request = 0.0

    async def close(self) -> None:
        if self._owns_client:
            await self.http.aclose()

    async def _throttle(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        async with self._rate_lock:
            elapsed = time.monotonic() - self._last_request
            wait = self.min_interval_seconds - elapsed
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def _get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        max_attempts = 3
        last_error: Exception | None = None
        for attempt in range(max_attempts):
            await self._throttle()
            try:
                response = await self.http.get(url, params=params, headers=headers)
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(backoff_seconds(attempt))
                    continue
                raise
            if response.status_code == 429:
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(
                        retry_after_seconds(
                            response.headers.get("Retry-After"),
                            default=float(self.settings.retry_after_seconds),
                        )
                    )
                    continue
                raise RateLimitedError(f"{self.name} rate limit reached")
            if response.status_code >= 500 and attempt + 1 < max_attempts:
                await asyncio.sleep(
                    retry_after_seconds(
                        response.headers.get("Retry-After"),
                        default=backoff_seconds(attempt),
                    )
                )
                continue
            response.raise_for_status()
            return response
        raise last_error or RuntimeError("request failed")

    async def _get_json(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self._get(url, params=params)
        return response.json()

    @abstractmethod
    async def search(
        self, query: str, *, limit: int = 10, year_from: int | None = None
    ) -> list[PaperCandidate]:
        raise NotImplementedError

    @abstractmethod
    async def get_by_id(self, identifier: str) -> PaperCandidate | None:
        raise NotImplementedError
