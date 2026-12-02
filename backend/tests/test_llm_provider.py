from __future__ import annotations

import json

import httpx
import pytest

from app.config import Settings
from app.errors import ExtractionFailedError
from app.llm import build_llm_provider
from app.llm.openai_compat import GeminiProvider, OpenAICompatibleProvider


def make_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def completion_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": '{"fields": []}'}}]},
    )


@pytest.mark.asyncio
async def test_gemini_provider_uses_compatible_endpoint_and_reasoning_effort():
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("authorization")
        captured["payload"] = json.loads(request.content)
        return completion_response()

    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="gemini-test-key",
        llm_reasoning_effort="low",
    )
    factory_provider = build_llm_provider(settings)
    assert isinstance(factory_provider, GeminiProvider)
    await factory_provider.close()

    client = make_client(handler)
    provider = GeminiProvider(settings=settings, http_client=client)
    assert provider.model_name == "gemini-3.5-flash-lite"

    result = await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    assert result == {"fields": []}
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert captured["authorization"] == "Bearer gemini-test-key"
    payload = captured["payload"]
    assert payload["model"] == "gemini-3.5-flash-lite"
    assert payload["reasoning_effort"] == "low"


@pytest.mark.asyncio
async def test_provider_honours_explicit_zero_temperature():
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return completion_response()

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="gemini-test-key",
        llm_temperature=0.7,
    )
    provider = GeminiProvider(settings=settings, http_client=client)
    await provider.generate_json(system="system", user="{}", task="summary", temperature=0.0)
    await client.aclose()

    assert captured["payload"]["temperature"] == 0.0


@pytest.mark.asyncio
async def test_openai_provider_omits_reasoning_effort_when_unset():
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return completion_response()

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_api_key="openai-test-key",
        llm_reasoning_effort=None,
    )
    provider = OpenAICompatibleProvider(settings=settings, http_client=client)
    await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    assert "reasoning_effort" not in captured["payload"]


@pytest.mark.asyncio
async def test_provider_redacts_api_key_from_error_messages():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid key: secret-gemini-key")

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="secret-gemini-key",
    )
    provider = GeminiProvider(settings=settings, http_client=client)

    with pytest.raises(ExtractionFailedError) as exc_info:
        await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    message = str(exc_info.value)
    assert "secret-gemini-key" not in message
    assert "[redacted]" in message


@pytest.mark.asyncio
async def test_provider_retries_429_and_respects_retry_after(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.llm.openai_compat.asyncio.sleep", fake_sleep)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return completion_response()

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="gemini-test-key",
        llm_reasoning_effort="low",
    )
    provider = GeminiProvider(settings=settings, http_client=client)
    result = await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    assert result == {"fields": []}
    assert calls == 2
    assert sleeps == [2.0]


@pytest.mark.asyncio
async def test_provider_retries_503_with_backoff(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.llm.openai_compat.asyncio.sleep", fake_sleep)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503)
        return completion_response()

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="gemini-test-key",
    )
    provider = GeminiProvider(settings=settings, http_client=client)
    result = await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    assert result == {"fields": []}
    assert calls == 2
    assert sleeps == [1.0]


@pytest.mark.asyncio
async def test_provider_raises_after_429_retries_without_leaking_key(monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("app.llm.openai_compat.asyncio.sleep", fake_sleep)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            headers={"Retry-After": "1"},
            text="rate limited for secret-gemini-key",
        )

    client = make_client(handler)
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        gemini_api_key="secret-gemini-key",
    )
    provider = GeminiProvider(settings=settings, http_client=client)

    with pytest.raises(ExtractionFailedError) as exc_info:
        await provider.generate_json(system="system", user="{}", task="summary")
    await client.aclose()

    assert calls == 3
    assert sleeps == [1.0, 1.0]
    assert "secret-gemini-key" not in str(exc_info.value)
    assert "[redacted]" in str(exc_info.value)
