from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    openai_api_key: str | None = None
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_base_url: str | None = None
    pinecone_api_key: str | None = None
    pinecone_index_name: str = "mvp-olive"
    pinecone_namespace: str = ""
    pinecone_cloud: str = "aws"
    pinecone_region: str = "eu-west-1"
    pinecone_dimension: int = 1536
    pinecone_metric: str = "cosine"
    tavily_api_key: str | None = None
    firecrawl_api_key: str | None = None
    cohere_api_key: str | None = None
    supabase_url: str | None = None
    supabase_key: str | None = None
    reviewer_password: str = "change-me"
    dataset_path: str = "data/FashionBrandsBerlin-RevenueBase.csv"
    local_db_path: str = "data/olive.sqlite3"
    local_index_path: str = "data/olive_vectors.npz"
    langchain_tracing_v2: bool = False
    langsmith_tracing: bool = False
    langsmith_endpoint: str = "https://eu.smith.langchain.com"
    langsmith_api_key: str | None = None
    langsmith_project: str = "olive-mvp-eu"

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
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
