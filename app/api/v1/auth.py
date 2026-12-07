"""OAuth2 (Google & GitHub), dev login, and current-user profile endpoints."""

from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import create_access_token, get_current_user
from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.db.database import get_db_engine
from app.db.models import User
from app.schemas.auth import (
    AuthProvidersResponse,
    DevLoginRequest,
    TokenResponse,
    UserProfileResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_profile(user: User, settings: Settings) -> UserProfileResponse:
    """Convert a User DB row into a UserProfileResponse with remaining quota."""
    remaining = max(0, settings.free_tier_daily_limit - user.daily_demo_calls)
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        avatar_url=user.avatar_url,
        oauth_provider=user.oauth_provider,
        daily_demo_calls=user.daily_demo_calls,
        free_tier_daily_limit=settings.free_tier_daily_limit,
        demo_calls_remaining=remaining,
    )


async def _upsert_oauth_user(
    engine: AsyncEngine,
    provider: str,
    sub: str,
    email: str,
    name: str,
    avatar_url: str | None,
) -> User:
    """Find an existing OAuth user or create a new one in SQLite."""
    async with AsyncSession(engine, expire_on_commit=False) as db:
        stmt = select(User).where(User.oauth_provider == provider, User.oauth_sub == sub)
        user = (await db.exec(stmt)).first()
        if user is None:
            user = User(
                email=email,
                name=name,
                avatar_url=avatar_url,
                oauth_provider=provider,
                oauth_sub=sub,
            )
        else:
            user.email = email
            user.name = name
            user.avatar_url = avatar_url
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


@router.get("/providers", response_model=AuthProvidersResponse, summary="List enabled login methods")
async def list_auth_providers(
    settings: Settings = Depends(get_app_settings),
) -> AuthProvidersResponse:
    """Tell the frontend which OAuth providers and dev login are available."""
    return AuthProvidersResponse(
        google=bool(settings.google_client_id and settings.google_client_secret),
        github=bool(settings.github_client_id and settings.github_client_secret),
        dev_login=(settings.environment == "development"),
    )


@router.get("/google/login", summary="Redirect to Google OAuth consent screen")
async def google_login(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Start Google OAuth2 authorization code flow."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="Google OAuth is not configured on this server.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    callback_url = str(request.url_for("google_callback"))
    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
        }
    )
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/google/callback", name="google_callback", summary="Handle Google OAuth callback")
async def google_callback(
    code: str,
    request: Request,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Exchange Google auth code for profile, issue JWT, and redirect to frontend."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="Google OAuth is not configured.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )

    callback_url = str(request.url_for("google_callback"))
    async with httpx.AsyncClient(timeout=10.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": callback_url,
                "grant_type": "authorization_code",
            },
        )
        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise RecallError(
                code="OAUTH_FAILED",
                message="Failed to exchange Google authorization code.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        user_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        profile = user_resp.json()

    user = await _upsert_oauth_user(
        engine=engine,
        provider="google",
        sub=str(profile["id"]),
        email=str(profile.get("email", "")),
        name=str(profile.get("name", "Google User")),
        avatar_url=profile.get("picture"),
    )
    jwt_token = create_access_token(user.id, settings)
    return RedirectResponse(f"{settings.frontend_url}/auth/callback?token={jwt_token}")


@router.get("/github/login", summary="Redirect to GitHub OAuth consent screen")
async def github_login(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Start GitHub OAuth2 authorization code flow."""
    if not settings.github_client_id or not settings.github_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="GitHub OAuth is not configured on this server.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    callback_url = str(request.url_for("github_callback"))
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": callback_url,
            "scope": "read:user user:email",
        }
    )
    return RedirectResponse(f"https://github.com/login/oauth/authorize?{params}")


@router.get("/github/callback", name="github_callback", summary="Handle GitHub OAuth callback")
async def github_callback(
    code: str,
    request: Request,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Exchange GitHub auth code for profile, issue JWT, and redirect to frontend."""
    if not settings.github_client_id or not settings.github_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="GitHub OAuth is not configured.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )

    callback_url = str(request.url_for("github_callback"))
    async with httpx.AsyncClient(timeout=10.0) as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
                "redirect_uri": callback_url,
            },
        )
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise RecallError(
                code="OAUTH_FAILED",
                message="Failed to exchange GitHub authorization code.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        user_resp = await client.get(
            "https://api.github.com/user",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        profile = user_resp.json()

    user = await _upsert_oauth_user(
        engine=engine,
        provider="github",
        sub=str(profile["id"]),
        email=str(profile.get("email") or f"{profile.get('login', 'user')}@github.local"),
        name=str(profile.get("name") or profile.get("login", "GitHub User")),
        avatar_url=profile.get("avatar_url"),
    )
    jwt_token = create_access_token(user.id, settings)
    return RedirectResponse(f"{settings.frontend_url}/auth/callback?token={jwt_token}")


@router.post("/dev-login", response_model=TokenResponse, summary="Development-only instant login")
async def dev_login(
    payload: DevLoginRequest,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    """Issue a JWT in development mode without requiring live OAuth keys."""
    if settings.environment != "development":
        raise RecallError(
            code="FORBIDDEN",
            message="Dev login is disabled outside development.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    user = await _upsert_oauth_user(
        engine=engine,
        provider="dev",
        sub=payload.email.lower(),
        email=payload.email.lower(),
        name=payload.name,
        avatar_url=None,
    )
    token = create_access_token(user.id, settings)
    return TokenResponse(access_token=token, user=_to_user_profile(user, settings))


@router.get("/me", response_model=UserProfileResponse, summary="Get current user profile")
async def get_me(
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    """Return the authenticated user's profile and remaining free-tier demo quota."""
    return _to_user_profile(user, settings)
