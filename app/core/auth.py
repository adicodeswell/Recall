"""JWT authentication, user lookup, and free demo-tier quota enforcement."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, status
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.db.database import get_db_engine
from app.db.models import User


def create_access_token(user_id: str, settings: Settings) -> str:
    """Sign a short-lived JWT access token for an authenticated user."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> str:
    """Verify a JWT access token and return its subject user_id."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        user_id = payload.get("sub")
        if not user_id:
            raise RecallError(
                code="INVALID_TOKEN",
                message="Authentication token is missing subject.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        return str(user_id)
    except jwt.PyJWTError as exc:
        raise RecallError(
            code="INVALID_TOKEN",
            message="Invalid or expired authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc


async def get_current_user(
    authorization: str | None = Header(default=None),
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> User:
    """FastAPI dependency that authenticates the caller via Bearer JWT."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise RecallError(
            code="UNAUTHORIZED",
            message="Bearer authentication token is required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = authorization[7:].strip()
    user_id = decode_access_token(token, settings)

    async with AsyncSession(engine, expire_on_commit=False) as db:
        user = await db.get(User, user_id)

    if user is None:
        raise RecallError(
            code="UNAUTHORIZED",
            message="User account was not found.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


async def check_and_consume_demo_quota(
    user: User,
    is_byok: bool,
    engine: AsyncEngine,
    settings: Settings,
) -> None:
    """Enforce daily free-tier limits when the user relies on the server's API key.

    BYOK requests (user-supplied API keys or local Ollama) bypass quota limits.
    """
    if is_byok:
        return

    now = datetime.now(timezone.utc)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        db_user = await db.get(User, user.id)
        if db_user is None:
            raise RecallError(
                code="UNAUTHORIZED",
                message="User account was not found.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        reset_at = db_user.demo_calls_reset_at
        if reset_at.tzinfo is None:
            reset_at = reset_at.replace(tzinfo=timezone.utc)

        if now - reset_at >= timedelta(hours=24):
            db_user.daily_demo_calls = 0
            db_user.demo_calls_reset_at = now

        if db_user.daily_demo_calls >= settings.free_tier_daily_limit:
            raise RecallError(
                code="DEMO_QUOTA_EXCEEDED",
                message=(
                    "Daily free demo limit reached. Paste your own LLM API key in "
                    "Settings to continue without limits."
                ),
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        db_user.daily_demo_calls += 1
        db.add(db_user)
        await db.commit()
