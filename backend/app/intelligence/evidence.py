from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import LLMProvider
from app.models.db import Chunk, Section
from app.models.schemas import (
    AnswerData,
    Confidence,
    Evidence,
    ExtractedField,
    WarningMessage,
)


@dataclass
class VerificationResult:
    fields: list[ExtractedField]
    dropped: int = 0
    warnings: list[WarningMessage] = field(default_factory=list)


@dataclass
class VerifiedItem:
    raw: dict[str, Any]
    evidence: list[Evidence]


@dataclass
class ItemVerification:
    items: list[VerifiedItem]
    dropped: int = 0
    warnings: list[WarningMessage] = field(default_factory=list)


@dataclass
class AnswerVerification:
    answer: AnswerData
    dropped: int = 0
    warnings: list[WarningMessage] = field(default_factory=list)


CONTEXT_BEFORE = 800
CONTEXT_AFTER = 300
SUPPORT_TEMPERATURE = 0.0
MAX_EXCERPT_CHARS = 1000


def normalise_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _parse_uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _confidence(value: Any) -> Confidence:
    return value if value in {"high", "medium", "low"} else "medium"


class EvidenceVerifier:
    def __init__(self, session: AsyncSession, paper_id: uuid.UUID, llm: LLMProvider) -> None:
        self.session = session
        self.paper_id = paper_id
        self.llm = llm
        self._cache_by_id: dict[uuid.UUID, tuple[Chunk, str, str]] = {}

    async def _load(self, chunk_ids: set[uuid.UUID]) -> None:
        missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in self._cache_by_id]
        if not missing:
            return
        rows = (
            await self.session.execute(
                select(Chunk, Section.name, Section.text)
                .join(Section, Chunk.section_id == Section.id)
                .where(Chunk.id.in_(missing))
            )
        ).all()
        for chunk, section_name, section_text in rows:
            self._cache_by_id[chunk.id] = (chunk, section_name, section_text)

    async def _verify_evidence(self, raw_evidence: list[dict[str, Any]]) -> list[Evidence]:
        parsed: list[tuple[uuid.UUID, dict[str, Any]]] = []
        for item in raw_evidence or []:
            chunk_id = _parse_uuid(item.get("chunk_id"))
            if chunk_id is not None:
                parsed.append((chunk_id, item))
        await self._load({chunk_id for chunk_id, _ in parsed})

        verified: list[Evidence] = []
        for chunk_id, item in parsed:
            row = self._cache_by_id.get(chunk_id)
            if row is None:
                continue
            chunk, section_name, _ = row
            if chunk.paper_id != self.paper_id:
                continue
            excerpt = normalise_text(str(item.get("excerpt") or ""))
            if len(excerpt) < 3 or len(excerpt) > MAX_EXCERPT_CHARS:
                continue
            if excerpt not in normalise_text(chunk.text):
                continue
            verified.append(
                Evidence(
                    paper_id=str(self.paper_id),
                    chunk_id=str(chunk.id),
                    section=section_name,
                    page=chunk.page_start,
                    excerpt=excerpt,
                    provenance="published",
                    confidence=_confidence(item.get("confidence")),
                )
            )
        return verified

    def _excerpt_context(self, evidence: Evidence) -> str:
        """Return the section text around an excerpt so the judge can read it in context.

        Section text is used rather than the chunk because a sentence can straddle a
        chunk boundary, which would hide the very context that explains an excerpt.
        """
        chunk_id = _parse_uuid(evidence.chunk_id)
        row = self._cache_by_id.get(chunk_id) if chunk_id is not None else None
        if row is None:
            return ""
        text = normalise_text(row[2])
        chunk_text = normalise_text(row[0].text)
        excerpt = normalise_text(evidence.excerpt)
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

    def _support_item(
        self,
        item_id: str,
        *,
        name: str | None,
        value: Any,
        evidence: list[Evidence],
    ) -> dict[str, Any]:
        contexts = [self._excerpt_context(item) for item in evidence]
        return {
            "id": item_id,
            "name": name,
            "value": str(value),
            "excerpts": [item.excerpt for item in evidence],
            "contexts": [context for context in contexts if context],
        }

    async def _support_verdicts(self, items: list[dict[str, Any]]) -> dict[str, bool]:
        if not items:
            return {}
        response = await self.llm.judge_support(items=items, temperature=SUPPORT_TEMPERATURE)
        raw_results = response.get("results") if isinstance(response, dict) else None
        verdicts: dict[str, bool] = {}
        if isinstance(raw_results, list):
            for item in raw_results:
                if not isinstance(item, dict) or item.get("id") is None:
                    continue
                verdicts[str(item["id"])] = item.get("supported") is True
        return verdicts

    async def _is_supported(self, *, name: str, value: Any, evidence: list[Evidence]) -> bool:
        verdicts = await self._support_verdicts(
            [self._support_item("item", name=name, value=value, evidence=evidence)]
        )
        return verdicts.get("item") is True

    async def verify_evidence(self, raw_evidence: list[dict[str, Any]]) -> list[Evidence]:
        """Public wrapper used by tools that verify free-standing evidence lists."""
        return await self._verify_evidence(raw_evidence)

    async def verify_claim(
        self,
        *,
        name: str,
        value: Any,
        evidence: list[Evidence],
    ) -> bool:
        """Public wrapper for the batched support judge on one claim."""
        return await self._is_supported(name=name, value=value, evidence=evidence)

    async def verify_fields(self, raw_fields: list[dict[str, Any]]) -> VerificationResult:
        results: list[ExtractedField | None] = [None] * len(raw_fields)
        pending: list[tuple[int, str | None, Any, list[Evidence]]] = []
        dropped = 0
        warnings: list[WarningMessage] = []
        for index, raw in enumerate(raw_fields):
            name = raw.get("name")
            if raw.get("status") == "not_reported":
                results[index] = ExtractedField(
                    name=name, status="not_reported", value=None, evidence=[]
                )
                continue
            value = raw.get("value")
            if raw.get("status") != "found" or value is None or value == "":
                dropped += 1
                warnings.append(
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=f"Dropped field {name!r}: missing value or invalid status.",
                    )
                )
                continue
            evidence = await self._verify_evidence(raw.get("evidence") or [])
            if not evidence:
                dropped += 1
                warnings.append(
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=(
                            f"Dropped field {name!r}: excerpt was missing, too long, "
                            "or not found in its chunk."
                        ),
                    )
                )
                continue
            pending.append((index, name, value, evidence))

        if pending:
            support_items = [
                self._support_item(str(position), name=name, value=value, evidence=evidence)
                for position, (_, name, value, evidence) in enumerate(pending)
            ]
            verdicts = await self._support_verdicts(support_items)
            for position, (index, name, value, evidence) in enumerate(pending):
                if verdicts.get(str(position)) is True:
                    results[index] = ExtractedField(
                        name=name, status="found", value=value, evidence=evidence
                    )
                else:
                    dropped += 1
                    warnings.append(
                        WarningMessage(
                            code="EVIDENCE_UNSUPPORTED",
                            message=(
                                f"Dropped field {name!r}: excerpt does not directly "
                                "support the value."
                            ),
                        )
                    )

        fields = [field for field in results if field is not None]
        return VerificationResult(fields=fields, dropped=dropped, warnings=warnings)

    async def verify_items(
        self,
        raw_items: list[dict[str, Any]],
        *,
        label: str = "item",
    ) -> ItemVerification:
        """Verify free-text items that carry one or more excerpts.

        Used by future-scope extraction. The same excerpt-exists and batched
        support checks as fields apply, but the item shape is text plus type.
        """
        results: list[VerifiedItem | None] = [None] * len(raw_items)
        pending: list[tuple[int, dict[str, Any], str, str, list[Evidence]]] = []
        dropped = 0
        warnings: list[WarningMessage] = []
        for index, raw in enumerate(raw_items):
            if not isinstance(raw, dict):
                dropped += 1
                warnings.append(
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=f"Dropped {label}: item is not an object.",
                    )
                )
                continue
            text = str(raw.get("text") or raw.get("value") or "").strip()
            item_type = str(raw.get("type") or raw.get("name") or label)
            if not text:
                dropped += 1
                warnings.append(
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=f"Dropped {label}: missing text.",
                    )
                )
                continue
            evidence = await self._verify_evidence(raw.get("evidence") or [])
            if not evidence:
                dropped += 1
                warnings.append(
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=(
                            f"Dropped {label} {text[:80]!r}: excerpt was missing, too long, "
                            "or not found in its chunk."
                        ),
                    )
                )
                continue
            pending.append((index, raw, text, item_type, evidence))

        if pending:
            support_items = [
                self._support_item(
                    str(position),
                    name="future_scope",
                    value=text,
                    evidence=evidence,
                )
                for position, (_, _, text, _, evidence) in enumerate(pending)
            ]
            verdicts = await self._support_verdicts(support_items)
            for position, (index, raw, text, _, evidence) in enumerate(pending):
                if verdicts.get(str(position)) is True:
                    results[index] = VerifiedItem(raw=raw, evidence=evidence)
                else:
                    dropped += 1
                    warnings.append(
                        WarningMessage(
                            code="EVIDENCE_UNSUPPORTED",
                            message=(
                                f"Dropped {label} {text[:80]!r}: excerpt does not "
                                "directly support it."
                            ),
                        )
                    )

        return ItemVerification(
            items=[item for item in results if item is not None],
            dropped=dropped,
            warnings=warnings,
        )

    async def verify_answer(
        self, raw: dict[str, Any], *, paper_id: uuid.UUID, question: str
    ) -> AnswerVerification:
        if raw.get("status") != "found" or not raw.get("value"):
            return AnswerVerification(
                answer=AnswerData(
                    paper_id=str(paper_id),
                    question=question,
                    status="not_reported",
                    value=None,
                    evidence=[],
                )
            )
        evidence = await self._verify_evidence(raw.get("evidence") or [])
        if not evidence:
            return AnswerVerification(
                answer=AnswerData(
                    paper_id=str(paper_id),
                    question=question,
                    status="not_reported",
                    value=None,
                    evidence=[],
                ),
                dropped=1,
                warnings=[
                    WarningMessage(
                        code="EVIDENCE_DROPPED",
                        message=(
                            "The answer was dropped because none of its excerpts were verified."
                        ),
                    )
                ],
            )
        if not await self._is_supported(name="answer", value=raw["value"], evidence=evidence):
            return AnswerVerification(
                answer=AnswerData(
                    paper_id=str(paper_id),
                    question=question,
                    status="not_reported",
                    value=None,
                    evidence=[],
                ),
                dropped=1,
                warnings=[
                    WarningMessage(
                        code="EVIDENCE_UNSUPPORTED",
                        message=(
                            "The answer was dropped because its excerpts do not directly "
                            "support it."
                        ),
                    )
                ],
            )
        return AnswerVerification(
            answer=AnswerData(
                paper_id=str(paper_id),
                question=question,
                status="found",
                value=str(raw["value"]),
                evidence=evidence,
                provenance="ai_suggested",
            )
        )
