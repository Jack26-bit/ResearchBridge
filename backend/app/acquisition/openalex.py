from __future__ import annotations

import re
from typing import Any

from app.acquisition.base import (
    BaseSourceClient,
    PaperCandidate,
    is_open_license,
    normalize_arxiv_id,
    normalize_doi,
)

ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([^/?#]+)", re.IGNORECASE)
WORK_SELECT = (
    "id,doi,title,display_name,publication_year,authorships,"
    "primary_location,best_oa_location,abstract_inverted_index"
)


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    if not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for position in positions:
            positioned.append((position, word))
    positioned.sort(key=lambda item: item[0])
    text = " ".join(word for _, word in positioned).strip()
    return text or None


class OpenAlexClient(BaseSourceClient):
    name = "openalex"
    min_interval_seconds = 0.1
    base_url = "https://api.openalex.org/works"

    async def search(
        self, query: str, *, limit: int = 10, year_from: int | None = None
    ) -> list[PaperCandidate]:
        params: dict[str, Any] = {
            "search": query,
            "per-page": min(max(limit * 2, 10), 50),
            "select": (
                "id,doi,title,display_name,publication_year,authorships,"
                "primary_location,best_oa_location,abstract_inverted_index"
            ),
        }
        if year_from is not None:
            params["filter"] = f"from_publication_date:{year_from}-01-01"
        mailto = self.settings.openalex_mailto or self.settings.contact_email
        if mailto:
            params["mailto"] = mailto
        payload = await self._get_json(self.base_url, params=params)
        results = [self._parse_work(work) for work in payload.get("results", [])]
        return [item for item in results if item is not None][:limit]

    async def get_by_id(self, identifier: str) -> PaperCandidate | None:
        doi = normalize_doi(identifier)
        if doi:
            params = {
                "filter": f"doi:{doi}",
                "per-page": 1,
                "select": (
                    "id,doi,title,display_name,publication_year,authorships,"
                    "primary_location,best_oa_location,abstract_inverted_index"
                ),
            }
            payload = await self._get_json(self.base_url, params=params)
            results = payload.get("results") or []
            return self._parse_work(results[0]) if results else None
        if identifier.startswith("https://openalex.org/"):
            payload = await self._get_json(identifier)
            return self._parse_work(payload)
        return None

    async def _work_id(self, doi: str | None) -> str | None:
        doi = normalize_doi(doi)
        if not doi:
            return None
        payload = await self._get_json(
            self.base_url,
            params={"filter": f"doi:{doi}", "per-page": 1, "select": "id"},
        )
        results = payload.get("results") or []
        if not results:
            return None
        work_id = str(results[0].get("id") or "")
        return work_id.rsplit("/", 1)[-1] or None

    async def get_references(self, doi: str | None, *, limit: int = 20) -> list[PaperCandidate]:
        work_id = await self._work_id(doi)
        if work_id is None:
            return []
        payload = await self._get_json(
            f"{self.base_url}/{work_id}",
            params={"select": "referenced_works"},
        )
        referenced = [
            str(item).rsplit("/", 1)[-1] for item in payload.get("referenced_works") or [] if item
        ][: min(max(limit, 1), 50)]
        if not referenced:
            return []
        works = await self._get_json(
            self.base_url,
            params={
                "filter": f"openalex_id:{'|'.join(referenced)}",
                "per-page": len(referenced),
                "select": WORK_SELECT,
            },
        )
        parsed = [self._parse_work(work) for work in works.get("results") or []]
        return [item for item in parsed if item is not None][:limit]

    async def get_citations(self, doi: str | None, *, limit: int = 20) -> list[PaperCandidate]:
        work_id = await self._work_id(doi)
        if work_id is None:
            return []
        payload = await self._get_json(
            self.base_url,
            params={
                "filter": f"cites:{work_id}",
                "per-page": min(max(limit, 1), 50),
                "select": WORK_SELECT,
            },
        )
        parsed = [self._parse_work(work) for work in payload.get("results") or []]
        return [item for item in parsed if item is not None][:limit]

    def _parse_work(self, work: dict[str, Any]) -> PaperCandidate | None:
        title = (work.get("display_name") or work.get("title") or "").strip()
        if not title:
            return None
        authors = []
        for authorship in work.get("authorships") or []:
            name = ((authorship.get("author") or {}).get("display_name") or "").strip()
            if name:
                authors.append({"name": name})
        primary = work.get("primary_location") or {}
        best_oa = work.get("best_oa_location") or {}
        source_info = primary.get("source") or {}
        best_oa_is_open = bool(best_oa) and best_oa.get("is_oa", True) is not False
        primary_is_open = primary.get("is_oa") is True or is_open_license(primary.get("license"))
        landing_url = (
            (best_oa.get("landing_page_url") if best_oa_is_open else None)
            or primary.get("landing_page_url")
            or work.get("id")
        )
        pdf_url = (best_oa.get("pdf_url") if best_oa_is_open else None) or (
            primary.get("pdf_url") if primary_is_open else None
        )
        license_value = (best_oa.get("license") if best_oa_is_open else None) or (
            primary.get("license") if primary_is_open else None
        )
        arxiv_id = None
        for location in (best_oa, primary):
            for key in ("landing_page_url", "pdf_url"):
                match = ARXIV_URL_RE.search(location.get(key) or "")
                if match:
                    arxiv_id = normalize_arxiv_id(match.group(1))
                    break
            if arxiv_id:
                break
        doi = normalize_doi(work.get("doi"))
        return PaperCandidate(
            source=self.name,
            title=title,
            authors=authors,
            year=work.get("publication_year"),
            venue=source_info.get("display_name"),
            abstract=reconstruct_abstract(work.get("abstract_inverted_index")),
            doi=doi,
            arxiv_id=arxiv_id,
            url=landing_url,
            pdf_url=pdf_url,
            license=license_value,
            access_status="full_text" if pdf_url else "abstract_only",
        )
