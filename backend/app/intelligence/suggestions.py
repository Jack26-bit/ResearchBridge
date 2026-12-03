from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.errors import AppError, ExtractionFailedError, IngestionPendingError
from app.intelligence.future_scope import extract_future_scope
from app.llm.prompts import suggestions_payload, system_prompt
from app.models.db import Paper
from app.models.schemas import (
    ImprovementSuggestion,
    ProjectAnalysis,
    SourceRef,
    SuggestionsData,
    WarningMessage,
)
from app.services.context import ServiceContext
from app.services.papers import get_paper

SUGGESTION_TEMPERATURE = 0.0
EFFORTS = {"small", "medium", "large"}


@dataclass
class SuggestionsOutcome:
    data: SuggestionsData
    papers: list[Paper] = field(default_factory=list)
    warnings: list[WarningMessage] = field(default_factory=list)
    dropped: int = 0


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _project_facts(project: ProjectAnalysis) -> list[str]:
    facts = [project.summary, project.task_type]
    facts.extend(project.stack)
    facts.extend(project.existing_methods)
    facts.extend(project.apparent_gaps)
    result: list[str] = []
    seen: set[str] = set()
    for fact in facts:
        text = str(fact or "").strip()
        if not text or text.casefold() == "unknown":
            continue
        key = _norm(text)
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _match_fact(candidate: str, facts: list[str]) -> str | None:
    wanted = _norm(candidate)
    if not wanted:
        return None
    for fact in facts:
        normalised = _norm(fact)
        if wanted == normalised or wanted in normalised or normalised in wanted:
            return fact
    return None


def _dedupe_warnings(warnings: list[WarningMessage]) -> list[WarningMessage]:
    result: list[WarningMessage] = []
    seen: set[tuple[str, str]] = set()
    for warning in warnings:
        key = (warning.code, warning.message)
        if key in seen:
            continue
        seen.add(key)
        result.append(warning)
    return result


async def _generate_suggestions(
    context: ServiceContext,
    *,
    project: ProjectAnalysis,
    items: list[dict[str, Any]],
    max_items: int,
) -> list[dict[str, Any]]:
    system = system_prompt("suggest_improvements")
    user = suggestions_payload(
        {
            "summary": project.summary,
            "stack": project.stack,
            "task_type": project.task_type,
            "existing_methods": project.existing_methods,
            "apparent_gaps": project.apparent_gaps,
        },
        items,
        max_items=max_items,
    )
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            raw = await context.llm.generate_json(
                system=system,
                user=user,
                task="suggest_improvements",
                temperature=SUGGESTION_TEMPERATURE,
            )
            suggestions = raw.get("suggestions")
            if not isinstance(suggestions, list) or not all(
                isinstance(item, dict) for item in suggestions
            ):
                raise ValueError("LLM response must contain a suggestions list")
            return suggestions
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                user = (
                    user + "\nThe previous response was invalid. Return only the JSON "
                    "object matching the schema. "
                    f"Error: {exc}"
                )
    raise ExtractionFailedError(f"Suggestion generation failed after one retry: {last_error}")


async def suggest_improvements(
    context: ServiceContext,
    project: ProjectAnalysis,
    paper_ids: list[str],
    *,
    max_items: int = 5,
) -> SuggestionsOutcome:
    papers: list[Paper] = []
    warnings: list[WarningMessage] = []
    scope_entries: list[dict[str, Any]] = []
    for paper_id in paper_ids:
        try:
            paper = await get_paper(context.session, paper_id, user=context.user)
        except AppError as exc:
            warnings.append(WarningMessage(code=exc.code, message=f"{paper_id}: {exc.message}"))
            continue
        papers.append(paper)
        try:
            scope = await extract_future_scope(context, str(paper.id))
        except IngestionPendingError as exc:
            warnings.append(
                WarningMessage(
                    code="INGESTION_PENDING",
                    message=f"{paper.title}: ingestion is still running ({exc.job_id}).",
                )
            )
            continue
        except Exception as exc:
            warnings.append(
                WarningMessage(
                    code="FUTURE_SCOPE_FAILED",
                    message=f"{paper.title}: {exc}",
                )
            )
            continue
        warnings.extend(scope.warnings)
        for index, item in enumerate(scope.data.items):
            scope_entries.append(
                {
                    "id": f"{paper.id}:{index}",
                    "paper": paper,
                    "item": item,
                }
            )

    if not scope_entries:
        warnings.append(
            WarningMessage(
                code="NO_FUTURE_SCOPE",
                message="No verified future-scope items were found for the selected papers.",
            )
        )
        return SuggestionsOutcome(
            data=SuggestionsData(project_summary=project.summary, suggestions=[]),
            papers=papers,
            warnings=_dedupe_warnings(warnings),
        )

    by_id = {entry["id"]: entry for entry in scope_entries}
    facts = _project_facts(project)
    item_payload = [
        {
            "id": entry["id"],
            "paper_id": str(entry["paper"].id),
            "paper_title": entry["paper"].title,
            "text": entry["item"].text,
            "type": entry["item"].type,
            "confidence": entry["item"].confidence,
            "evidence": [
                {
                    "section": evidence.section,
                    "page": evidence.page,
                    "excerpt": evidence.excerpt,
                }
                for evidence in entry["item"].evidence
            ],
        }
        for entry in scope_entries
    ]
    raw_suggestions = await _generate_suggestions(
        context,
        project=project,
        items=item_payload,
        max_items=max_items,
    )

    suggestions: list[ImprovementSuggestion] = []
    seen: set[tuple[str, str]] = set()
    dropped = 0
    for raw in raw_suggestions:
        scope_id = str(raw.get("future_scope_id") or "").strip()
        entry = by_id.get(scope_id)
        if entry is None:
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="UNSUPPORTED_SUGGESTION",
                    message=(f"Dropped suggestion with unknown future_scope_id {scope_id!r}."),
                )
            )
            continue
        text = str(raw.get("suggestion") or "").strip()
        if not text:
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="UNSUPPORTED_SUGGESTION",
                    message="Dropped suggestion with no suggestion text.",
                )
            )
            continue
        project_fact = _match_fact(str(raw.get("project_fact") or ""), facts)
        if project_fact is None:
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="UNSUPPORTED_SUGGESTION",
                    message=(
                        "Dropped suggestion with no project fact from the analysed project context."
                    ),
                )
            )
            continue
        item = entry["item"]
        if not item.evidence:
            dropped += 1
            warnings.append(
                WarningMessage(
                    code="UNSUPPORTED_SUGGESTION",
                    message="Dropped suggestion with no linked paper passage.",
                )
            )
            continue
        key = (scope_id, _norm(text))
        if key in seen:
            continue
        seen.add(key)
        effort = str(raw.get("effort") or "").strip().lower()
        if effort not in EFFORTS:
            effort = "medium"
        paper = entry["paper"]
        suggestions.append(
            ImprovementSuggestion(
                suggestion=text,
                authors_statement=item.text,
                future_scope=item,
                project_fact=project_fact,
                benefit=str(raw.get("benefit") or "").strip()
                or "Addresses the linked project fact.",
                effort=effort,
                related_papers=[
                    SourceRef(paper_id=str(paper.id), title=paper.title, url=paper.url)
                ],
            )
        )
        if len(suggestions) >= max_items:
            break

    if not suggestions:
        warnings.append(
            WarningMessage(
                code="NO_SUGGESTIONS",
                message="No suggestion linked both a paper passage and a project fact.",
            )
        )
    return SuggestionsOutcome(
        data=SuggestionsData(project_summary=project.summary, suggestions=suggestions),
        papers=papers,
        warnings=_dedupe_warnings(warnings),
        dropped=dropped,
    )
