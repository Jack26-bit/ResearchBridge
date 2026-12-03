"""Independent citation checks for extracted claims.

A claim passes when every excerpt exists verbatim in its cited chunk and the
support judge says the excerpts directly support the claimed value. The judge
is the same prompt and temperature used by the production evidence verifier.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.evidence import (
    CONTEXT_AFTER,
    CONTEXT_BEFORE,
    SUPPORT_TEMPERATURE,
    normalise_text,
)
from app.llm.base import LLMProvider
from app.models.db import Chunk, Section

BATCH_SIZE = 8


@dataclass
class CitationState:
    claim: dict[str, Any]
    excerpts_exist: bool
    support: bool | None = None
    reason: str | None = None
    judge_error: str | None = None


def _parse_uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _context_for(row: tuple[Chunk, str, str], excerpt: str) -> str:
    chunk, _, section_text = row
    text = normalise_text(section_text)
    chunk_text = normalise_text(chunk.text)
    chunk_start = text.find(chunk_text)
    if chunk_start >= 0:
        position = text.find(excerpt, chunk_start, chunk_start + len(chunk_text))
    else:
        position = text.find(excerpt)
    if position < 0:
        return ""
    start = max(0, position - CONTEXT_BEFORE)
    end = min(len(text), position + len(excerpt) + CONTEXT_AFTER)
    return text[start:end]


def build_claims(
    paper_key: str,
    paper_id: str,
    extractions: dict[str, Any],
    *,
    raw: bool = False,
) -> list[dict[str, Any]]:
    """Build citation claims from live extraction outcomes.

    raw=True uses the model's fields before the support filter. The evidence
    still has to exist in its cited chunk; only the support judgement is
    skipped by the caller's metric split.
    """
    claims: list[dict[str, Any]] = []
    for kind in ("summary", "methodology", "results"):
        outcome = extractions.get(kind) or {}
        key = "raw_fields" if raw else "fields"
        for index, field in enumerate(outcome.get(key) or []):
            if field.get("status") != "found":
                continue
            claims.append(
                {
                    "claim_id": f"{paper_key}:{kind}:{index}:{field.get('name')}",
                    "paper_key": paper_key,
                    "paper_id": paper_id,
                    "task": kind,
                    "field": field.get("name"),
                    "value": field.get("value"),
                    "evidence": field.get("evidence") or [],
                }
            )
    return claims


async def _load_chunks(
    session: AsyncSession,
    chunk_ids: set[uuid.UUID],
) -> dict[uuid.UUID, tuple[Chunk, str, str]]:
    if not chunk_ids:
        return {}
    rows = (
        await session.execute(
            select(Chunk, Section.name, Section.text)
            .join(Section, Chunk.section_id == Section.id)
            .where(Chunk.id.in_(chunk_ids))
        )
    ).all()
    return {
        chunk.id: (chunk, section_name, section_text) for chunk, section_name, section_text in rows
    }


async def _judge_batch(
    llm: LLMProvider,
    states: list[CitationState],
) -> None:
    items: list[dict[str, Any]] = []
    for state in states:
        claim = state.claim
        evidence: list[dict[str, Any]] = claim.get("evidence") or []
        excerpts: list[str] = []
        contexts: list[str] = []
        for item in evidence:
            excerpt = normalise_text(item.get("excerpt"))
            if excerpt:
                excerpts.append(excerpt)
            context = item.get("_context")
            if context:
                contexts.append(context)
        items.append(
            {
                "id": claim["claim_id"],
                "name": claim.get("field"),
                "value": str(claim.get("value")),
                "excerpts": excerpts,
                "contexts": contexts,
            }
        )
    try:
        response = await llm.judge_support(items=items, temperature=SUPPORT_TEMPERATURE)
    except Exception as exc:  # judge failure is not a failed citation
        for state in states:
            state.judge_error = str(exc)
        return
    raw_results = response.get("results") if isinstance(response, dict) else None
    verdicts: dict[str, bool] = {}
    if isinstance(raw_results, list):
        for item in raw_results:
            if isinstance(item, dict) and item.get("id") is not None:
                verdicts[str(item["id"])] = item.get("supported") is True
    for state in states:
        claim_id = state.claim["claim_id"]
        if claim_id not in verdicts:
            state.judge_error = "support judge returned no verdict"
            continue
        state.support = verdicts[claim_id]
        if not state.support:
            state.reason = "judge_rejected"


async def audit_citations(
    session: AsyncSession,
    llm: LLMProvider | None,
    claims: list[dict[str, Any]],
    *,
    judge_support: bool = True,
) -> dict[str, Any]:
    """Check every claim's excerpts and support, returning aggregate metrics."""
    if not claims:
        return {
            "status": "no_claims",
            "claims": 0,
            "with_evidence": 0,
            "excerpt_exists": 0,
            "excerpt_exists_rate": None,
            "supported_claims": 0,
            "judged_claims": 0,
            "citation_support_rate": None,
            "judge_errors": 0,
            "failures": [],
            "details": [],
        }

    chunk_ids: set[uuid.UUID] = set()
    for claim in claims:
        for evidence in claim.get("evidence") or []:
            chunk_id = _parse_uuid(evidence.get("chunk_id"))
            if chunk_id is not None:
                chunk_ids.add(chunk_id)
    rows = await _load_chunks(session, chunk_ids)

    states: list[CitationState] = []
    for claim in claims:
        evidence = claim.get("evidence") or []
        all_exist = bool(evidence)
        enriched: list[dict[str, Any]] = []
        for item in evidence:
            chunk_id = _parse_uuid(item.get("chunk_id"))
            row = rows.get(chunk_id) if chunk_id is not None else None
            excerpt = normalise_text(item.get("excerpt"))
            exists = bool(
                row is not None
                and excerpt
                and row[0].paper_id == uuid.UUID(str(claim["paper_id"]))
                and excerpt in normalise_text(row[0].text)
            )
            context = _context_for(row, excerpt) if exists and row is not None else ""
            enriched.append({**item, "exists": exists, "_context": context})
            all_exist = all_exist and exists
        claim["evidence"] = [
            {key: value for key, value in item.items() if not key.startswith("_")}
            for item in enriched
        ]
        state = CitationState(
            claim=claim,
            excerpts_exist=all_exist,
            support=False if not all_exist else None,
            reason=None if all_exist else "excerpt_not_in_chunk",
        )
        states.append(state)

    if judge_support and llm is not None:
        pending = [state for state in states if state.excerpts_exist]
        for start in range(0, len(pending), BATCH_SIZE):
            await _judge_batch(llm, pending[start : start + BATCH_SIZE])
    else:
        for state in states:
            if state.excerpts_exist:
                state.judge_error = "support judge disabled"

    evaluated = [state for state in states if state.excerpts_exist and state.support is not None]
    supported = [state for state in evaluated if state.support]
    judge_errors = [state for state in states if state.judge_error]
    existence_ok = [state for state in states if state.excerpts_exist]
    failures = [
        {
            "claim_id": state.claim["claim_id"],
            "paper_key": state.claim.get("paper_key"),
            "task": state.claim.get("task"),
            "field": state.claim.get("field"),
            "value": str(state.claim.get("value"))[:400],
            "excerpts": [
                str(item.get("excerpt") or "")[:500] for item in state.claim.get("evidence") or []
            ],
            "reason": state.reason or state.judge_error,
        }
        for state in states
        if not state.excerpts_exist or state.support is False or state.judge_error
    ]
    if judge_errors and evaluated:
        status = "partial"
    elif judge_errors and not evaluated:
        status = "not_run"
    else:
        status = "computed"
    return {
        "status": status,
        "claims": len(states),
        "with_evidence": sum(1 for state in states if state.claim.get("evidence")),
        "excerpt_exists": len(existence_ok),
        "excerpt_exists_rate": len(existence_ok) / len(states),
        "supported_claims": len(supported),
        "judged_claims": len(evaluated),
        "citation_support_rate": (len(supported) / len(evaluated) if evaluated else None),
        "judge_errors": len(judge_errors),
        "failures": failures,
        "details": [
            {
                "claim_id": state.claim["claim_id"],
                "paper_key": state.claim.get("paper_key"),
                "task": state.claim.get("task"),
                "field": state.claim.get("field"),
                "value": str(state.claim.get("value")),
                "excerpts": [
                    str(item.get("excerpt") or "") for item in state.claim.get("evidence") or []
                ],
                "excerpts_exist": state.excerpts_exist,
                "support": state.support,
                "reason": state.reason or state.judge_error,
            }
            for state in states
        ],
    }
