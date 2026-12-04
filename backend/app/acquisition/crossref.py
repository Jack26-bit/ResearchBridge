from __future__ import annotations

import re
from html import unescape
from typing import Any

from app.acquisition.base import (
    BaseSourceClient,
    PaperCandidate,
    is_open_license,
    normalize_doi,
)

TAG_RE = re.compile(r"<[^>]+>")


def strip_markup(value: str | None) -> str | None:
    if not value:
        return None
    text = unescape(TAG_RE.sub(" ", value))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


class CrossrefClient(BaseSourceClient):
    name = "crossref"
    min_interval_seconds = 0.2
    base_url = "https://api.crossref.org/works"

    async def search(
        self, query: str, *, limit: int = 10, year_from: int | None = None
    ) -> list[PaperCandidate]:
        params: dict[str, Any] = {"query": query, "rows": min(max(limit * 2, 10), 50)}
        if year_from is not None:
            params["filter"] = f"from-pub-date:{year_from}-01-01"
        mailto = self.settings.crossref_mailto or self.settings.contact_email
        if mailto:
            params["mailto"] = mailto
        payload = await self._get_json(self.base_url, params=params)
        items = (payload.get("message") or {}).get("items") or []
        results = [self._parse_item(item) for item in items]
        return [item for item in results if item is not None][:limit]

    async def get_by_id(self, identifier: str) -> PaperCandidate | None:
        doi = normalize_doi(identifier)
        if not doi:
            return None
        payload = await self._get_json(f"{self.base_url}/{doi}")
        message = payload.get("message") or {}
        return self._parse_item(message)

    def _parse_item(self, item: dict[str, Any]) -> PaperCandidate | None:
        titles = item.get("title") or []
        title = strip_markup(titles[0] if titles else None)
        if not title:
            return None
        authors = []
        for author in item.get("author") or []:
            name = " ".join(
                part for part in (author.get("given"), author.get("family")) if part
            ).strip()
            if name:
                authors.append({"name": name})
        year = None
        for key in ("published-print", "published-online", "issued"):
            date_parts = ((item.get(key) or {}).get("date-parts") or [[None]])[0]
            if date_parts and date_parts[0]:
                year = int(date_parts[0])
                break
        container = item.get("container-title") or []
        licenses = item.get("license") or []
        license_url = licenses[0].get("URL") if licenses else None
        open_license = next(
            (entry.get("URL") for entry in licenses if is_open_license(entry.get("URL"))),
            None,
        )
        pdf_url = None
        if open_license:
            for link in item.get("link") or []:
                if (link.get("content-type") or "").lower() == "application/pdf":
                    pdf_url = link.get("URL")
                    break
        doi = normalize_doi(item.get("DOI"))
        return PaperCandidate(
            source=self.name,
            title=title,
            authors=authors,
            year=year,
            venue=container[0] if container else None,
            abstract=strip_markup(item.get("abstract")),
            doi=doi,
            arxiv_id=None,
            url=item.get("URL") or (f"https://doi.org/{doi}" if doi else None),
            pdf_url=pdf_url,
            license=open_license or license_url,
            access_status="full_text" if pdf_url else "abstract_only",
        )
