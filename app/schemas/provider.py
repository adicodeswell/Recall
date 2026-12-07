"""Schemas for LLM provider key validation."""

from pydantic import BaseModel

from app.core.security import ProviderName


class ProviderValidateRequest(BaseModel):
    """Payload for testing a user-supplied LLM provider key before a session."""

    provider: ProviderName
    api_key: str | None = None
    model: str | None = None


class ProviderValidateResponse(BaseModel):
    """Result of a live structured-output validation ping against a provider."""

    valid: bool
    provider: ProviderName
    model: str
    message: str
