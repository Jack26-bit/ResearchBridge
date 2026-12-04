from __future__ import annotations

import re
from xml.etree import ElementTree

from app.acquisition.base import (
    ARXIV_LICENSE_LABEL,
    BaseSourceClient,
    PaperCandidate,
    normalize_arxiv_id,
    normalize_doi,
)

ATOM = "http://www.w3.org/2005/Atom"
ARXIV = "http://arxiv.org/schemas/atom"
NS = {"atom": ATOM, "arxiv": ARXIV}


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class ArxivClient(BaseSourceClient):
    name = "arxiv"
    min_interval_seconds = 3.0
    base_url = "https://export.arxiv.org/api/query"

    async def search(
        self, query: str, *, limit: int = 10, year_from: int | None = None
    ) -> list[PaperCandidate]:
        params = {
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max(limit * 2, 10),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
        response = await self._get(self.base_url, params=params)
        candidates = self._parse_feed(response.text)
        if year_from is not None:
            candidates = [
                item for item in candidates if item.year is None or item.year >= year_from
            ]
        return candidates[:limit]

    async def get_by_id(self, identifier: str) -> PaperCandidate | None:
        arxiv_id = normalize_arxiv_id(identifier)
        if not arxiv_id:
            return None
        response = await self._get(
            self.base_url,
            params={"id_list": arxiv_id, "max_results": 1},
        )
        candidates = self._parse_feed(response.text)
        return candidates[0] if candidates else None

    def _parse_feed(self, payload: str) -> list[PaperCandidate]:
        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError:
            return []
        results: list[PaperCandidate] = []
        for entry in root.findall("atom:entry", NS):
            raw_id = _clean(entry.findtext("atom:id", default="", namespaces=NS))
            arxiv_id = normalize_arxiv_id(raw_id)
            if not arxiv_id:
                continue
            title = _clean(entry.findtext("atom:title", default="", namespaces=NS))
            abstract = _clean(entry.findtext("atom:summary", default="", namespaces=NS))
            published = _clean(entry.findtext("atom:published", default="", namespaces=NS))
            year = int(published[:4]) if published[:4].isdigit() else None
            authors = [
                {"name": _clean(author.findtext("atom:name", default="", namespaces=NS))}
                for author in entry.findall("atom:author", NS)
            ]
            doi = normalize_doi(entry.findtext("arxiv:doi", default="", namespaces=NS))
            journal_ref = _clean(entry.findtext("arxiv:journal_ref", default="", namespaces=NS))
            landing_url = None
            pdf_url = None
            for link in entry.findall("atom:link", NS):
                href = link.attrib.get("href")
                title_attr = link.attrib.get("title", "")
                rel = link.attrib.get("rel", "")
                if title_attr == "pdf":
                    pdf_url = href
                elif rel == "alternate":
                    landing_url = href
            results.append(
                PaperCandidate(
                    source=self.name,
                    title=title,
                    authors=[author for author in authors if author["name"]],
                    year=year,
                    venue=journal_ref or None,
                    abstract=abstract or None,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    url=landing_url or f"https://arxiv.org/abs/{arxiv_id}",
                    pdf_url=pdf_url or f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                    license=ARXIV_LICENSE_LABEL,
                    access_status="full_text",
                )
            )
        return results
