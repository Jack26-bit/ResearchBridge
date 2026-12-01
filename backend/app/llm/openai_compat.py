from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings, get_settings
from app.errors import ExtractionFailedError
from app.llm.base import LLMProvider, extract_json_object


class OpenAICompatibleProvider(LLMProvider):
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.model_name = self.settings.llm_model
        self._owns_client = http_client is None
        self.http = http_client or httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds)

    async def close(self) -> None:
        if self._owns_client:
            await self.http.aclose()

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        task: str,
    ) -> dict[str, Any]:
        if not self.settings.llm_api_key:
            raise ExtractionFailedError(
                "LLM_API_KEY is not set; use LLM_PROVIDER=extractive for local demo"
            )
        url = f"{self.settings.llm_base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
            "response_format": {"type": "json_object"},
        }
        response = await self._post(url, payload)
        if response.status_code >= 400 and "response_format" in response.text:
            payload.pop("response_format", None)
            response = await self._post(url, payload)
        if response.status_code >= 400:
            raise ExtractionFailedError(
                f"LLM request failed ({response.status_code}): {response.text[:300]}"
            )
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ExtractionFailedError("LLM response did not contain message content") from exc
        return extract_json_object(content)

    async def _post(self, url: str, payload: dict[str, Any]) -> httpx.Response:
        try:
            return await self.http.post(
                url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            raise ExtractionFailedError(f"LLM request failed: {exc}") from exc
