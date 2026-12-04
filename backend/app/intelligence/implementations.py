from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx
from sqlalchemy import select

from app.models.db import Paper, Section
from app.models.schemas import (
    ImplementationRepo,
    ImplementationsData,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.papers import get_paper

GITHUB_REPO_RE = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
RESERVED_REPO_NAMES = {
    "about",
    "blob",
    "collections",
    "features",
    "issues",
    "login",
    "marketplace",
    "pulls",
    "raw",
    "search",
    "settings",
    "signup",
    "sponsors",
    "topics",
    "tree",
}
PWC_PAPERS_URL = "https://paperswithcode.com/api/v1/papers/"
PWC_REPOS_URL = "https://paperswithcode.com/api/v1/papers/{paper_id}/repositories/"
GITHUB_API_URL = "https://api.github.com/repos/{owner}/{repo}"


@dataclass
class RepositoryCandidate:
    name: str
    url: str
    owner: str | None = None
    framework: str | None = None
    stars: int | None = None
    license: str | None = None
    linked_from: str = ""
    source: str = "paper"
    github_owner: str | None = None
    github_repo: str | None = None


@dataclass
class ImplementationsOutcome:
    data: ImplementationsData
    paper: Paper
    warnings: list[WarningMessage] = field(default_factory=list)


def _normalise_repo_url(url: str) -> str:
    text = url.strip().rstrip("/")
    if text.endswith(".git"):
        text = text[:-4]
    return text


def _github_parts(url: str) -> tuple[str, str] | None:
    match = GITHUB_REPO_RE.search(url)
    if not match:
        return None
    owner, repo = match.group(1), match.group(2)
    repo = repo.removesuffix(".git").rstrip("/")
    if repo.casefold() in RESERVED_REPO_NAMES:
        return None
    return owner, repo


def _add_candidate(
    candidates: dict[str, RepositoryCandidate],
    *,
    url: str,
    name: str | None,
    linked_from: str,
    source: str,
    owner: str | None = None,
    framework: str | None = None,
    stars: int | None = None,
    license: str | None = None,
) -> None:
    normalised = _normalise_repo_url(url)
    if not normalised:
        return
    parts = _github_parts(normalised)
    if parts is None and "github.com" in normalised:
        return
    existing = candidates.get(normalised)
    if existing is not None:
        existing.linked_from = existing.linked_from or linked_from
        existing.framework = existing.framework or framework
        existing.stars = existing.stars if existing.stars is not None else stars
        existing.license = existing.license or license
        return
    github_owner, github_repo = parts if parts else (None, None)
    candidates[normalised] = RepositoryCandidate(
        name=name or github_repo or normalised.rsplit("/", 1)[-1],
        url=normalised,
        owner=owner or github_owner,
        framework=framework,
        stars=stars,
        license=license,
        linked_from=linked_from,
        source=source,
        github_owner=github_owner,
        github_repo=github_repo,
    )


async def _linked_repositories(
    context: ServiceContext,
    paper: Paper,
    warnings: list[WarningMessage],
) -> dict[str, RepositoryCandidate]:
    candidates: dict[str, RepositoryCandidate] = {}
    sources = {
        "paper URL": paper.url or "",
        "paper PDF URL": paper.pdf_url or "",
        "paper abstract": paper.abstract or "",
    }
    for linked_from, text in sources.items():
        if not text:
            continue
        for match in GITHUB_REPO_RE.finditer(text):
            _add_candidate(
                candidates,
                url=match.group(0),
                name=match.group(2),
                linked_from=linked_from,
                source="paper",
            )

    rows = (
        await context.session.execute(select(Section.text).where(Section.paper_id == paper.id))
    ).scalars()
    for text in rows:
        for match in GITHUB_REPO_RE.finditer(text or ""):
            _add_candidate(
                candidates,
                url=match.group(0),
                name=match.group(2),
                linked_from="paper text",
                source="paper",
            )

    if paper.arxiv_id:
        try:
            response = await context.acquisition.http.get(
                PWC_PAPERS_URL,
                params={"arxiv_id": paper.arxiv_id},
            )
            response.raise_for_status()
            payload = response.json()
            for item in payload.get("results") or []:
                pwc_id = item.get("id")
                if not pwc_id:
                    continue
                repos_response = await context.acquisition.http.get(
                    PWC_REPOS_URL.format(paper_id=pwc_id)
                )
                repos_response.raise_for_status()
                repos_payload = repos_response.json()
                for repo_entry in repos_payload.get("results") or []:
                    repository = repo_entry.get("repository") or repo_entry
                    url = repository.get("url") or repository.get("github_url")
                    if not url:
                        continue
                    _add_candidate(
                        candidates,
                        url=url,
                        name=repository.get("name"),
                        linked_from="Papers with Code",
                        source="paperswithcode",
                        owner=repository.get("owner"),
                        framework=repository.get("framework"),
                        stars=repository.get("stars"),
                        license=repository.get("license"),
                    )
        except (httpx.HTTPError, ValueError) as exc:
            warnings.append(
                WarningMessage(
                    code="SOURCE_UNAVAILABLE",
                    message=f"Papers with Code repository lookup failed: {exc}",
                )
            )
    return candidates


async def _enrich_github(
    context: ServiceContext,
    candidate: RepositoryCandidate,
    warnings: list[WarningMessage],
) -> None:
    if not candidate.github_owner or not candidate.github_repo:
        return
    try:
        response = await context.acquisition.http.get(
            GITHUB_API_URL.format(
                owner=candidate.github_owner,
                repo=candidate.github_repo,
            ),
            headers={"Accept": "application/vnd.github+json"},
        )
        if response.status_code == 404:
            return
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        warnings.append(
            WarningMessage(
                code="REPOSITORY_METADATA_UNAVAILABLE",
                message=f"GitHub metadata was unavailable for {candidate.url}: {exc}",
            )
        )
        return
    candidate.name = payload.get("name") or candidate.name
    candidate.owner = (payload.get("owner") or {}).get("login") or candidate.owner
    candidate.stars = payload.get("stargazers_count")
    candidate.license = (payload.get("license") or {}).get("spdx_id") or candidate.license
    candidate.framework = candidate.framework or payload.get("language")
    candidate.url = payload.get("html_url") or candidate.url


async def find_implementation(
    context: ServiceContext,
    paper_id: str,
    *,
    limit: int = 5,
) -> ImplementationsOutcome:
    paper = await get_paper(context.session, paper_id, user=context.user)
    warnings: list[WarningMessage] = []
    candidates = await _linked_repositories(context, paper, warnings)
    selected = list(candidates.values())[: max(1, min(limit, 10))]
    for candidate in selected:
        await _enrich_github(context, candidate, warnings)

    repositories = [
        ImplementationRepo(
            name=candidate.name,
            url=candidate.url,
            owner=candidate.owner,
            framework=candidate.framework,
            stars=candidate.stars,
            license=candidate.license,
            linked_from=candidate.linked_from,
            source=candidate.source,
        )
        for candidate in selected
    ]
    if not repositories:
        warnings.append(
            WarningMessage(
                code="NO_IMPLEMENTATION",
                message=(
                    "No repository was linked from the paper, its source pages or "
                    "a source API. No repository was guessed."
                ),
            )
        )
    return ImplementationsOutcome(
        data=ImplementationsData(
            paper_id=str(paper.id),
            repositories=repositories,
        ),
        paper=paper,
        warnings=warnings,
    )
