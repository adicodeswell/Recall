"""Async SQLite/SQLModel engine initialization and FastAPI dependency."""

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import Settings, get_app_settings


def create_db_engine(database_url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine for the configured database URL."""
    return create_async_engine(database_url, echo=False)


async def _ensure_user_id_columns(conn) -> None:
    """Add missing columns to legacy SQLite tables created before schema updates."""
    migrations = [
        ("conceptschedule", "user_id", "VARCHAR NOT NULL DEFAULT ''"),
        ("attemptrecord", "user_id", "VARCHAR NOT NULL DEFAULT ''"),
        ("documentrecord", "content_hash", "VARCHAR"),
        ("user", "password_hash", "VARCHAR"),
        ("user", "role", "VARCHAR NOT NULL DEFAULT 'user'"),
    ]
    for table, col_name, col_def in migrations:
        rows = (await conn.execute(text(f"PRAGMA table_info({table})"))).fetchall()
        columns = {row[1] for row in rows}
        if columns and col_name not in columns:
            await conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
            )


async def init_db(engine: AsyncEngine) -> None:
    """Create all SQLModel database tables and apply safe column upgrades."""
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        if engine.dialect.name == "sqlite":
            await _ensure_user_id_columns(conn)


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
