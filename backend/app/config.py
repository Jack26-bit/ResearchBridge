from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ResearchBridge"
    environment: str = "local"
    database_url: str = (
        "postgresql+asyncpg://researchbridge:researchbridge@localhost:5432/researchbridge"
    )
    storage_dir: Path = BACKEND_DIR / ".data"
    project_root: Path = REPO_DIR
    max_upload_bytes: int = 25 * 1024 * 1024

    # Auth
    token_hash_pepper: str = ""
    demo_email: str = "demo@researchbridge.local"
    demo_api_token: str = ""
    researchbridge_api_token: str = ""

    # Ingestion
    ingestion_wait_seconds: int = 60
    retry_after_seconds: int = 5
    chunk_size: int = 1200
    chunk_overlap: int = 200
    http_timeout_seconds: float = 30.0
    contact_email: str = "researchbridge@example.com"

    # Embeddings
    embedding_provider: str = "sentence_transformers"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    embedding_device: str = "cpu"

    # LLM
    llm_provider: str = "openai"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_reasoning_effort: str | None = None
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1800
    llm_timeout_seconds: float = 60.0

    # Gemini's OpenAI-compatible endpoint. LLM_API_KEY takes precedence when set.
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_model: str = "gemini-3.5-flash-lite"

    # Academic source APIs
    semantic_scholar_api_key: str = ""
    openalex_mailto: str = ""
    crossref_mailto: str = ""

    # Search
    default_search_sources: list[str] = Field(
        default_factory=lambda: ["arxiv", "openalex", "semanticscholar", "crossref"]
    )

    # Browser clients. Keep this narrow in production. Chrome extension IDs are
    # 32 characters in the a-p range; the extension still needs the API token.
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
    )
    cors_origin_regex: str = r"chrome-extension://[a-p]{32}"

    @property
    def pdf_dir(self) -> Path:
        return self.storage_dir / "pdfs"

    @property
    def user_agent(self) -> str:
        return f"ResearchBridge/0.1 (mailto:{self.contact_email})"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
