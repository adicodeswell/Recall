"""Healthcheck endpoint for liveness and readiness verification."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.config import Settings, get_app_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Service health and component readiness status."""

    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    environment: str
    byok_mode: str
    database_status: Literal["not_configured", "ready"]
    embedding_model: str
    embedding_status: Literal["not_loaded", "ready"]


@router.get("/health", response_model=HealthResponse, summary="Service healthcheck")
async def healthcheck(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Return service version and component readiness."""
    index_loaded = getattr(request.app.state, "index_store", None) is not None
    db_ready = getattr(request.app.state, "db_initialized", False)
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        byok_mode=settings.byok_mode,
        database_status="ready" if db_ready else "not_configured",
        embedding_model=settings.embedding_model,
        embedding_status="ready" if index_loaded else "not_loaded",
    )
