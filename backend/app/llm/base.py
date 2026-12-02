from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

from app.errors import ExtractionFailedError
from app.llm.prompts import SUPPORT_SYSTEM_PROMPT, support_payload


class LLMProvider(ABC):
    model_name: str

    @abstractmethod
    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        task: str,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    async def judge_support(
        self,
        *,
        items: list[dict[str, Any]],
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Ask the provider whether excerpts directly support extracted values."""
        return await self.generate_json(
            system=SUPPORT_SYSTEM_PROMPT,
            user=support_payload(items),
            task="evidence_support",
            temperature=temperature,
        )

    async def close(self) -> None:
        return None


def extract_json_object(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ExtractionFailedError("LLM did not return a JSON object") from None
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ExtractionFailedError(f"LLM returned invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ExtractionFailedError("LLM JSON output must be an object")
    return value
