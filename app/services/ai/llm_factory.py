"""Unified LangChain chat model factory, structured output helper, and BYOK validator."""

import logging
from typing import Any, TypeVar

from fastapi import status
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.core.security import LLMConfig
from app.schemas.provider import ProviderValidateResponse

logger = logging.getLogger("recall")
T = TypeVar("T", bound=BaseModel)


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
        return ChatGroq(
            model=config.model,
            api_key=config.api_key,
            temperature=temperature,
            max_tokens=2048,
        )
    if config.provider == "openai":
        return ChatOpenAI(model=config.model, api_key=config.api_key, temperature=temperature)
    if config.provider == "anthropic":
        return ChatAnthropic(model=config.model, api_key=config.api_key, temperature=temperature)
    if config.provider == "gemini":
        return ChatGoogleGenerativeAI(model=config.model, google_api_key=config.api_key)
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


def invoke_structured_chain(
    chat_model: BaseChatModel,
    system_prompt: str,
    human_prompt: str,
    inputs: dict[str, Any],
    schema: type[T],
) -> T:
    """Invoke a prompt chain and parse structured output reliably across providers.

    Uses JSON mode with explicit schema instructions on Groq to avoid
    tool_use_failed errors caused by strict tool-call argument parsing.
    """
    if isinstance(chat_model, ChatGroq):
        parser = PydanticOutputParser(pydantic_object=schema)
        escaped_instructions = parser.get_format_instructions().replace("{", "{{").replace("}", "}}")
        full_system = f"{system_prompt}\n\n{escaped_instructions}"
        prompt = ChatPromptTemplate.from_messages(
            [("system", full_system), ("human", human_prompt)]
        )
        structured_llm = chat_model.with_structured_output(schema, method="json_mode")
    else:
        prompt = ChatPromptTemplate.from_messages(
            [("system", system_prompt), ("human", human_prompt)]
        )
        structured_llm = chat_model.with_structured_output(schema)

    chain = prompt | structured_llm

    try:
        result = chain.invoke(inputs)
    except RecallError:
        raise
    except Exception as exc:
        raise map_provider_error(exc) from exc

    if isinstance(result, schema):
        return result
    return schema.model_validate(result)


def map_provider_error(exc: Exception) -> RecallError:
    """Translate upstream LLM SDK errors into clear, actionable RecallError responses."""
    raw = str(exc)
    text = raw.lower()
    logger.warning("LLM provider call failed: %s", raw)

    auth_markers = (
        "401",
        "403",
        "invalid api key",
        "api_key_invalid",
        "api key not valid",
        "unauthorized",
        "authentication",
        "permission_denied",
    )
    if any(marker in text for marker in auth_markers):
        return RecallError(
            code="INVALID_API_KEY",
            message="The provided LLM API key was rejected by the provider.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    quota_markers = ("429", "413", "request too large", "tokens per minute", "rate limit", "quota", "resource_exhausted")
    if any(marker in text for marker in quota_markers):
        return RecallError(
            code="PROVIDER_RATE_LIMIT",
            message="LLM provider token or rate limit exceeded. Try fewer questions or retry shortly.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if "404" in text or "not found" in text or "model" in text:
        return RecallError(
            code="LLM_BAD_REQUEST",
            message=f"Model or request rejected by provider: {raw[:180]}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return RecallError(
        code="LLM_PROVIDER_ERROR",
        message=f"LLM provider call failed: {raw[:180]}",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def validate_provider_key(
    config: LLMConfig,
    settings: Settings,
    model_override: BaseChatModel | None = None,
) -> ProviderValidateResponse:
    """Run a minimal structured-output call to verify key and model compatibility."""
    chat_model = model_override or create_chat_model(config, settings, temperature=0.0)
    invoke_structured_chain(
        chat_model=chat_model,
        system_prompt="You are a connectivity check. Return JSON with ok=true.",
        human_prompt="Ping",
        inputs={},
        schema=_PingOutput,
    )

    return ProviderValidateResponse(
        valid=True,
        provider=config.provider,
        model=config.model,
        message="API key and structured output verified.",
    )
