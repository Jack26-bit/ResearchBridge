from __future__ import annotations

from app.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.extractive import ExtractiveProvider
from app.llm.openai_compat import GeminiProvider, OpenAICompatibleProvider


def build_llm_provider(settings: Settings | None = None) -> LLMProvider:
    cfg = settings or get_settings()
    if cfg.llm_provider in {"extractive", "local", "test"}:
        return ExtractiveProvider()
    if cfg.llm_provider in {"gemini", "google"}:
        return GeminiProvider(settings=cfg)
    if cfg.llm_provider in {"openai", "openai_compatible", "openai-compatible"}:
        return OpenAICompatibleProvider(settings=cfg)
    raise ValueError(f"Unknown LLM provider: {cfg.llm_provider}")


__all__ = ["LLMProvider", "build_llm_provider"]
