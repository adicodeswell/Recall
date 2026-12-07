"""JWT authentication, password hashing, role authorization, and demo quota."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, status
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.db.database import get_db_engine
from app.db.models import User


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    _, salt, expected_hex = parts
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def create_access_token(user_id: str, settings: Settings, role: str = "user") -> str:
    """Sign a JWT access token carrying user_id and role."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def create_oauth_state(provider: str, settings: Settings) -> str:
    """Sign a short-lived CSRF state token for OAuth2 redirects."""
    now = datetime.now(timezone.utc)
    payload = {
        "provider": provider,
        "nonce": secrets.token_hex(12),
        "type": "oauth_state",
        "exp": now + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def verify_oauth_state(state: str | None, expected_provider: str, settings: Settings) -> None:
    """Validate the OAuth2 CSRF state token returned by the provider."""
    if not state:
        raise RecallError(
            code="INVALID_OAUTH_STATE",
            message="Missing OAuth state parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        payload = jwt.decode(state, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise RecallError(
            code="INVALID_OAUTH_STATE",
            message="Invalid or expired OAuth state parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    if payload.get("type") != "oauth_state" or payload.get("provider") != expected_provider:
        raise RecallError(
            code="INVALID_OAUTH_STATE",
            message="OAuth state mismatch.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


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


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """Authorization dependency restricting access to admin users."""
    if user.role != "admin":
        raise RecallError(
            code="FORBIDDEN",
            message="Admin privileges are required for this action.",
            status_code=status.HTTP_403_FORBIDDEN,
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
