"""BYOK (Bring Your Own Key) header resolution and provider key selection."""

from typing import Literal

from fastapi import Header, status
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import RecallError

ProviderName = Literal["groq", "openai", "anthropic", "gemini", "ollama"]

DEFAULT_MODELS: dict[str, str] = {
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.1",
}


class LLMConfig(BaseModel):
    """Resolved per-request LLM provider, model, and in-memory API key."""

    provider: ProviderName
    model: str
    api_key: str | None = None
    is_byok: bool = False


def _get_server_key(provider: str, settings: Settings) -> str | None:
    """Look up the fallback server API key for a given provider from settings."""
    key_map = {
        "groq": settings.groq_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
        "gemini": settings.gemini_api_key,
    }
    return key_map.get(provider)


def resolve_llm_config(
    settings: Settings,
    x_llm_provider: str | None = None,
    x_llm_api_key: str | None = None,
    x_llm_model: str | None = None,
) -> LLMConfig:
    """Resolve provider, model, and API key from request headers or server settings.

    Respects BYOK_MODE (optional, required, disabled). User keys stay in memory
    for the current request only and are never logged or persisted.
    """
    raw_provider = (x_llm_provider or settings.default_llm_provider).strip().lower()
    if raw_provider not in DEFAULT_MODELS:
        raise RecallError(
            code="UNSUPPORTED_PROVIDER",
            message=f"Unsupported LLM provider '{raw_provider}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    provider: ProviderName = raw_provider  # type: ignore[assignment]
    model = (x_llm_model or DEFAULT_MODELS[provider]).strip()
    user_key = x_llm_api_key.strip() if x_llm_api_key else None

    if provider == "ollama":
        return LLMConfig(provider=provider, model=model, api_key=None, is_byok=True)

    using_user_key = False
    if settings.byok_mode == "disabled":
        resolved_key = _get_server_key(provider, settings)
    elif settings.byok_mode == "required":
        resolved_key = user_key
        using_user_key = bool(user_key)
    else:
        using_user_key = bool(user_key)
        resolved_key = user_key or _get_server_key(provider, settings)

    if not resolved_key:
        raise RecallError(
            code="API_KEY_REQUIRED",
            message=f"An API key is required for provider '{provider}'.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return LLMConfig(
        provider=provider,
        model=model,
        api_key=resolved_key,
        is_byok=using_user_key,
    )


def llm_headers_dependency(
    x_llm_provider: str | None = Header(default=None),
    x_llm_api_key: str | None = Header(default=None),
    x_llm_model: str | None = Header(default=None),
) -> tuple[str | None, str | None, str | None]:
    """Extract optional BYOK LLM headers from an incoming FastAPI request."""
    return (x_llm_provider, x_llm_api_key, x_llm_model)
