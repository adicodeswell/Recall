"""Endpoints for validating user-supplied LLM provider keys."""

from fastapi import APIRouter, Depends, Request

from app.core.auth import get_current_user
from app.core.config import Settings, get_app_settings
from app.core.security import resolve_llm_config
from app.db.models import User
from app.schemas.provider import ProviderValidateRequest, ProviderValidateResponse
from app.services.ai.llm_factory import validate_provider_key

router = APIRouter(prefix="/providers", tags=["providers"])


@router.post(
    "/validate",
    response_model=ProviderValidateResponse,
    summary="Validate an LLM provider API key and structured-output support",
)
async def validate_provider(
    payload: ProviderValidateRequest,
    request: Request,
    _user: User = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
) -> ProviderValidateResponse:
    """Verify a user-pasted API key before starting a diagnostic session."""
    config = resolve_llm_config(
        settings=settings,
        x_llm_provider=payload.provider,
        x_llm_api_key=payload.api_key,
        x_llm_model=payload.model,
    )
    model_override = getattr(request.app.state, "chat_model_override", None)
    return validate_provider_key(config=config, settings=settings, model_override=model_override)
