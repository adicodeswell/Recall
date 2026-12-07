"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from fastapi import Request
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Recall FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Recall Backend"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:8501"]
    )

    # BYOK & LLM Defaults
    byok_mode: Literal["optional", "required", "disabled"] = "optional"
    default_llm_provider: Literal["groq", "openai", "anthropic", "gemini", "ollama"] = "groq"
    groq_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"

    # Ingestion & Limits
    max_file_size_mb: int = 50
    max_pages: int = 1500
    min_chars_per_pdf_page: int = 50
    min_text_chars: int = 20
    default_chunk_size: int = 1000
    default_chunk_overlap: int = 150

    # Storage & Embeddings
    database_url: str = "sqlite+aiosqlite:///./recall.db"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Auth (OAuth + JWT) & Free Demo Tier
    jwt_secret: str = "change-me-in-production-use-long-random-secret"
    jwt_expire_minutes: int = 60 * 24 * 7
    frontend_url: str = "http://localhost:3000"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    github_client_id: str | None = None
    github_client_secret: str | None = None
    free_tier_daily_limit: int = 10

    def configured_secrets(self) -> list[str]:
        """Return non-empty secret values so logging filters can redact them."""
        candidates = [
            self.groq_api_key,
            self.openai_api_key,
            self.anthropic_api_key,
            self.gemini_api_key,
            self.jwt_secret,
            self.google_client_secret,
            self.github_client_secret,
        ]
        return [value for value in candidates if value]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


def get_app_settings(request: Request) -> Settings:
    """Return the Settings instance attached to the current FastAPI app state."""
    return request.app.state.settings
