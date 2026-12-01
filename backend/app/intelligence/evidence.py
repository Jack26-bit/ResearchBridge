from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
class AnswerVerification:
    answer: AnswerData
    dropped: int = 0
    warnings: list[WarningMessage] = field(default_factory=list)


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
    def __init__(self, session: AsyncSession, paper_id: uuid.UUID) -> None:
        self.session = session
        self.paper_id = paper_id
        self._chunks: dict[uuid.UUID, tuple[Chunk, str]] | None = None
        self._cache_by_id: dict[uuid.UUID, tuple[Chunk, str]] = {}

    async def _load(self, chunk_ids: set[uuid.UUID]) -> None:
        missing = [chunk_id for chunk_id in chunk_ids if chunk_id not in self._cache_by_id]
        if not missing:
            return
        rows = (
            await self.session.execute(
                select(Chunk, Section.name)
                .join(Section, Chunk.section_id == Section.id)
                .where(Chunk.id.in_(missing))
            )
        ).all()
        for chunk, section_name in rows:
            self._cache_by_id[chunk.id] = (chunk, section_name)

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
            chunk, section_name = row
            if chunk.paper_id != self.paper_id:
                continue
            excerpt = normalise_text(str(item.get("excerpt") or ""))
            if len(excerpt) < 3:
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

    async def verify_fields(self, raw_fields: list[dict[str, Any]]) -> VerificationResult:
        fields: list[ExtractedField] = []
        dropped = 0
        warnings: list[WarningMessage] = []
        for raw in raw_fields:
            name = raw.get("name")
            if raw.get("status") == "not_reported":
                fields.append(
                    ExtractedField(name=name, status="not_reported", value=None, evidence=[])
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
                        message=f"Dropped field {name!r}: excerpt was not found in its chunk.",
                    )
                )
                continue
            fields.append(ExtractedField(name=name, status="found", value=value, evidence=evidence))
        return VerificationResult(fields=fields, dropped=dropped, warnings=warnings)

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
