from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.errors import ExtractionFailedError
from app.llm.base import LLMProvider, extract_json_object
from app.retry import backoff_seconds, retry_after_seconds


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

    def _redact(self, text: str) -> str:
        """Never let an API key reach an error message or a log line."""
        key = self.settings.llm_api_key
        return text.replace(key, "[redacted]") if key else text

    async def close(self) -> None:
        if self._owns_client:
            await self.http.aclose()

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        task: str,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        if not self.settings.llm_api_key:
            raise ExtractionFailedError(
                "LLM API key is not set; set LLM_API_KEY or GEMINI_API_KEY, "
                "or use LLM_PROVIDER=extractive for local demo"
            )
        url = f"{self.settings.llm_base_url.rstrip('/')}/chat/completions"
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": (self.settings.llm_temperature if temperature is None else temperature),
            "max_tokens": self.settings.llm_max_tokens,
            "response_format": {"type": "json_object"},
        }
        if self.settings.llm_reasoning_effort:
            payload["reasoning_effort"] = self.settings.llm_reasoning_effort
        response = await self._post(url, payload)
        if response.status_code >= 400 and "response_format" in response.text:
            payload.pop("response_format", None)
            response = await self._post(url, payload)
        if response.status_code >= 400:
            detail = self._redact(response.text)[:300]
            raise ExtractionFailedError(f"LLM request failed ({response.status_code}): {detail}")
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ExtractionFailedError("LLM response did not contain message content") from exc
        return extract_json_object(content)

    async def _post(self, url: str, payload: dict[str, Any]) -> httpx.Response:
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                response = await self.http.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.settings.llm_api_key}",
                        "Content-Type": "application/json",
                    },
                )
            except httpx.HTTPError as exc:
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(backoff_seconds(attempt))
                    continue
                raise ExtractionFailedError(
                    f"LLM request failed: {self._redact(str(exc))}"
                ) from exc
            if response.status_code == 429 and attempt + 1 < max_attempts:
                await asyncio.sleep(
                    retry_after_seconds(
                        response.headers.get("Retry-After"),
                        default=float(self.settings.retry_after_seconds),
                    )
                )
                continue
            if response.status_code >= 500 and attempt + 1 < max_attempts:
                await asyncio.sleep(
                    retry_after_seconds(
                        response.headers.get("Retry-After"),
                        default=backoff_seconds(attempt),
                    )
                )
                continue
            return response
        raise ExtractionFailedError("LLM request failed after retries")


class GeminiProvider(OpenAICompatibleProvider):
    """Gemini through Google's OpenAI-compatible chat completions endpoint."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        cfg = settings or get_settings()
        gemini_settings = cfg.model_copy(
            update={
                "llm_api_key": cfg.llm_api_key or cfg.gemini_api_key,
                "llm_base_url": cfg.gemini_base_url,
                "llm_model": cfg.gemini_model,
            }
        )
        super().__init__(settings=gemini_settings, http_client=http_client)
