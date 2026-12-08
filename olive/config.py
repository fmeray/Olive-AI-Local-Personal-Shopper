"""Typed application settings loaded from the environment and ``.env``."""

from __future__ import annotations

import hmac
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REVIEWER_PASSWORD = "change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"
    max_upload_mb: int = 10
    chat_log_retention_days: int = 90

    # Chat agent (Google Gemini). Flash follows the persona (e.g. reply language) better than Flash-Lite.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash"
    gemini_max_tokens: int = 8192
    # Structured brand-profile extraction is simple, so the cheapest tier suffices.
    gemini_extraction_model: str = "gemini-3.5-flash-lite"

    # Embeddings: 1536-dim to match the Pinecone index. Without a Gemini key a
    # local hash embedding is used for the local index.
    gemini_embedding_model: str = "gemini-embedding-2"
    pinecone_api_key: str | None = None
    pinecone_index_name: str = "mvp-olive"
    pinecone_namespace: str = ""
    pinecone_cloud: str = "aws"
    pinecone_region: str = "eu-west-1"
    pinecone_dimension: int = 1536
    pinecone_metric: str = "cosine"
    tavily_api_key: str | None = None
    firecrawl_api_key: str | None = None
    reviewer_password: str = DEFAULT_REVIEWER_PASSWORD
    dataset_path: str = "data/FashionBrandsBerlin-RevenueBase.csv"
    local_db_path: str = "data/olive.sqlite3"
    local_index_path: str = "data/olive_vectors.npz"
    # None = not set: tracing then turns on automatically when an API key exists.
    langchain_tracing_v2: bool | None = None
    langchain_api_key: str | None = None
    langchain_endpoint: str | None = None
    langchain_project: str | None = None
    langsmith_tracing: bool | None = None
    langsmith_endpoint: str | None = None
    langsmith_api_key: str | None = None
    langsmith_project: str | None = None

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"prod", "production"}

    @property
    def reviewer_enabled(self) -> bool:
        """The reviewer area is locked in production until a real password is set."""
        return bool(self.reviewer_password) and not (
            self.is_production and self.reviewer_password == DEFAULT_REVIEWER_PASSWORD
        )

    def check_reviewer_password(self, candidate: str | None) -> bool:
        if not candidate or not self.reviewer_enabled:
            return False
        return hmac.compare_digest(candidate.encode(), self.reviewer_password.encode())

    @property
    def dataset_file(self) -> Path:
        return ROOT / self.dataset_path

    @property
    def db_file(self) -> Path:
        return ROOT / self.local_db_path

    @property
    def index_file(self) -> Path:
        return ROOT / self.local_index_path

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def tracing_enabled(self) -> bool:
        flags = [flag for flag in (self.langsmith_tracing, self.langchain_tracing_v2) if flag is not None]
        if flags:
            return any(flags)
        return bool(self.tracing_api_key)

    @property
    def tracing_api_key(self) -> str | None:
        return self.langsmith_api_key or self.langchain_api_key

    @property
    def tracing_endpoint(self) -> str:
        # LangSmith SDK traffic must use the API endpoint, not the dashboard URL.
        return (
            self.langsmith_endpoint
            or self.langchain_endpoint
            or "https://eu.api.smith.langchain.com"
        )

    @property
    def tracing_project(self) -> str:
        return self.langsmith_project or self.langchain_project or "olive-mvp-eu"


def configure_langsmith(settings: Settings) -> None:
    """Expose tracing settings to the LangSmith SDK via environment variables."""
    enabled = "true" if settings.tracing_enabled else "false"
    os.environ["LANGSMITH_TRACING"] = enabled
    os.environ["LANGCHAIN_TRACING_V2"] = enabled
    os.environ["LANGSMITH_ENDPOINT"] = settings.tracing_endpoint
    os.environ["LANGCHAIN_ENDPOINT"] = settings.tracing_endpoint
    os.environ["LANGSMITH_PROJECT"] = settings.tracing_project
    os.environ["LANGCHAIN_PROJECT"] = settings.tracing_project
    if settings.tracing_api_key:
        os.environ["LANGSMITH_API_KEY"] = settings.tracing_api_key
        os.environ["LANGCHAIN_API_KEY"] = settings.tracing_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
