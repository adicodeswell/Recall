"""Aggregated v1 API router."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.providers import router as providers_router
from app.api.v1.revisions import router as revisions_router
from app.api.v1.sessions import router as sessions_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(providers_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(sessions_router)
api_v1_router.include_router(revisions_router)
