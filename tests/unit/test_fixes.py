"""Unit tests for legacy SQLite migration and LLM provider error mapping."""

from pathlib import Path

from sqlalchemy import text

from app.db.database import create_db_engine, init_db
from app.services.ai.llm_factory import map_provider_error


async def test_init_db_adds_user_id_to_legacy_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    engine = create_db_engine(f"sqlite+aiosqlite:///{db_path}")

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE conceptschedule (id VARCHAR PRIMARY KEY, document_id VARCHAR, topic VARCHAR)"
            )
        )
        await conn.execute(
            text(
                "CREATE TABLE attemptrecord (id VARCHAR PRIMARY KEY, session_id VARCHAR, topic VARCHAR)"
            )
        )

    await init_db(engine)

    async with engine.begin() as conn:
        sched_cols = {
            row[1] for row in (await conn.execute(text("PRAGMA table_info(conceptschedule)"))).fetchall()
        }
        attempt_cols = {
            row[1] for row in (await conn.execute(text("PRAGMA table_info(attemptrecord)"))).fetchall()
        }

    await engine.dispose()
    assert "user_id" in sched_cols
    assert "user_id" in attempt_cols


def test_map_provider_error_handles_gemini_and_surfaces_details() -> None:
    gemini_err = map_provider_error(RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID"))
    assert gemini_err.code == "INVALID_API_KEY"
    assert gemini_err.status_code == 401

    quota_err = map_provider_error(RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"))
    assert quota_err.code == "PROVIDER_RATE_LIMIT"
    assert quota_err.status_code == 429

    model_err = map_provider_error(RuntimeError("404 models/bad-model is not found"))
    assert model_err.code == "LLM_BAD_REQUEST"
    assert model_err.status_code == 400
    assert "bad-model" in model_err.message
