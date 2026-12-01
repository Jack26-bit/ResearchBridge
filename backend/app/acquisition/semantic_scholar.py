from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from app.acquisition.base import (
    BaseSourceClient,
    PaperCandidate,
    normalize_arxiv_id,
    normalize_doi,
)

FIELDS = (
    "paperId,externalIds,title,abstract,year,venue,authors,openAccessPdf,"
    "publicationDate,url,publicationTypes"
)


class SemanticScholarClient(BaseSourceClient):
    name = "semanticscholar"
    min_interval_seconds = 1.0
    base_url = "https://api.semanticscholar.org/graph/v1/paper/search"

    def _headers(self) -> dict[str, str]:
        if self.settings.semantic_scholar_api_key:
            return {"x-api-key": self.settings.semantic_scholar_api_key}
        return {}

    async def search(
        self, query: str, *, limit: int = 10, year_from: int | None = None
    ) -> list[PaperCandidate]:
        params: dict[str, Any] = {
            "query": query,
            "limit": min(max(limit * 2, 10), 100),
            "fields": FIELDS,
        }
        if year_from is not None:
            params["year"] = f"{year_from}-"
        payload = await self._get_json_with_headers(self.base_url, params=params)
        results = [self._parse_paper(item) for item in payload.get("data", [])]
        return [item for item in results if item is not None][:limit]

    async def _get_json_with_headers(self, url: str, *, params: dict[str, Any]) -> Any:
        response = await self._get(url, params=params, headers=self._headers())
        return response.json()

    async def get_by_id(self, identifier: str) -> PaperCandidate | None:
        arxiv_id = normalize_arxiv_id(identifier)
        doi = normalize_doi(identifier)
        if arxiv_id:
            paper_id = f"arXiv:{arxiv_id}"
        elif doi:
            paper_id = f"DOI:{doi}"
        else:
            return None
        url = (
            "https://api.semanticscholar.org/graph/v1/paper/"
            f"{quote(paper_id, safe=':')}?fields={FIELDS}"
        )
        try:
            response = await self._get(url, headers=self._headers())
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            raise
        return self._parse_paper(response.json())

    def _parse_paper(self, paper: dict[str, Any]) -> PaperCandidate | None:
        title = (paper.get("title") or "").strip()
        if not title:
            return None
        external = paper.get("externalIds") or {}
        open_pdf = paper.get("openAccessPdf") or {}
        pdf_url = open_pdf.get("url")
        authors = [
            {"name": (author.get("name") or "").strip()}
            for author in paper.get("authors") or []
            if (author.get("name") or "").strip()
        ]
        return PaperCandidate(
            source=self.name,
            title=title,
            authors=authors,
            year=paper.get("year"),
            venue=paper.get("venue") or None,
            abstract=(paper.get("abstract") or "").strip() or None,
            doi=normalize_doi(external.get("DOI")),
            arxiv_id=normalize_arxiv_id(external.get("ArXiv")),
            url=paper.get("url"),
            pdf_url=pdf_url,
            access_status="full_text" if pdf_url else "abstract_only",
        )
