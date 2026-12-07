"""Unified LangChain chat model factory and BYOK key validator."""

from fastapi import status
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.core.security import LLMConfig
from app.schemas.provider import ProviderValidateResponse


class _PingOutput(BaseModel):
    """Minimal structured output schema used to test provider compatibility."""

    ok: bool


def create_chat_model(
    config: LLMConfig,
    settings: Settings,
    temperature: float = 0.2,
) -> BaseChatModel:
    """Instantiate a LangChain chat model for the resolved provider and key."""
    if config.provider == "groq":
        return ChatGroq(model=config.model, api_key=config.api_key, temperature=temperature)
    if config.provider == "openai":
        return ChatOpenAI(model=config.model, api_key=config.api_key, temperature=temperature)
    if config.provider == "anthropic":
        return ChatAnthropic(model=config.model, api_key=config.api_key, temperature=temperature)
    if config.provider == "gemini":
        return ChatGoogleGenerativeAI(
            model=config.model, google_api_key=config.api_key, temperature=temperature
        )
    if config.provider == "ollama":
        from langchain_community.chat_models import ChatOllama

        return ChatOllama(
            model=config.model,
            base_url=settings.ollama_base_url,
            temperature=temperature,
        )

    raise RecallError(
        code="UNSUPPORTED_PROVIDER",
        message=f"Unsupported provider '{config.provider}'.",
        status_code=status.HTTP_400_BAD_REQUEST,
    )


def map_provider_error(exc: Exception) -> RecallError:
    """Translate upstream LLM SDK errors into consistent RecallError responses."""
    text = str(exc).lower()
    if "401" in text or "invalid api key" in text or "unauthorized" in text or "authentication" in text:
        return RecallError(
            code="INVALID_API_KEY",
            message="The provided LLM API key was rejected by the provider.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if "429" in text or "rate limit" in text or "quota" in text:
        return RecallError(
            code="PROVIDER_RATE_LIMIT",
            message="LLM provider rate limit or quota exceeded. Please retry shortly.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    return RecallError(
        code="LLM_PROVIDER_ERROR",
        message="LLM provider call failed.",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def validate_provider_key(
    config: LLMConfig,
    settings: Settings,
    model_override: BaseChatModel | None = None,
) -> ProviderValidateResponse:
    """Run a minimal structured-output call to verify key and model compatibility."""
    chat_model = model_override or create_chat_model(config, settings, temperature=0.0)
    structured = chat_model.with_structured_output(_PingOutput)

    try:
        structured.invoke("Reply with ok=true.")
    except RecallError:
        raise
    except Exception as exc:
        raise map_provider_error(exc) from exc

    return ProviderValidateResponse(
        valid=True,
        provider=config.provider,
        model=config.model,
        message="API key and structured output verified.",
    )
