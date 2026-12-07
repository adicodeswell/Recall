"""Async SQLite/SQLModel engine initialization and FastAPI dependency."""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import Settings, get_app_settings


def create_db_engine(database_url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine for the configured database URL."""
    return create_async_engine(database_url, echo=False)


async def init_db(engine: AsyncEngine) -> None:
    """Create all SQLModel database tables if they do not yet exist."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_db_engine(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> AsyncEngine:
    """Return the app-scoped async DB engine, initializing tables if needed."""
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        engine = create_db_engine(settings.database_url)
        await init_db(engine)
        request.app.state.db_engine = engine
        request.app.state.db_initialized = True
    return engine


async def open_db_session(engine: AsyncEngine) -> AsyncSession:
    """Create an AsyncSession bound to the given engine."""
    return AsyncSession(engine, expire_on_commit=False)
