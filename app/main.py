"""FastAPI application factory and entrypoint."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.embeddings import Embeddings

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.database import create_db_engine, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize logging and database tables, then release resources on shutdown."""
    settings: Settings = app.state.settings
    level = logging.DEBUG if settings.debug else logging.INFO
    logger = configure_logging(level=level, secrets=settings.configured_secrets())
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)

    if app.state.db_engine is None:
        engine = create_db_engine(settings.database_url)
        await init_db(engine)
        app.state.db_engine = engine
        app.state.db_initialized = True

    yield

    if app.state.db_engine is not None:
        await app.state.db_engine.dispose()
    logger.info("Shutting down %s", settings.app_name)


def create_app(
    settings: Settings | None = None,
    embeddings: Embeddings | None = None,
) -> FastAPI:
    """Create and configure the Recall FastAPI application."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.embeddings = embeddings
    app.state.index_store = None
    app.state.session_store = None
    app.state.chat_model_override = None
    app.state.db_engine = None
    app.state.db_initialized = False

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=resolved_settings.api_v1_prefix)
    return app


app = create_app()
