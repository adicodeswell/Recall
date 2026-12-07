"""Email/password, OAuth2 (Google & GitHub), dev login, and user profile endpoints."""

from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.auth import (
    create_access_token,
    create_oauth_state,
    get_current_user,
    hash_password,
    verify_oauth_state,
    verify_password,
)
from app.core.config import Settings, get_app_settings
from app.core.exceptions import RecallError
from app.db.database import get_db_engine
from app.db.models import User
from app.schemas.auth import (
    AuthProvidersResponse,
    DevLoginRequest,
    LoginRequest,
    RegisterRequest,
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
        role=user.role,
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
    """Tell the frontend which authentication methods are available."""
    return AuthProvidersResponse(
        email_password=True,
        google=bool(settings.google_client_id and settings.google_client_secret),
        github=bool(settings.github_client_id and settings.github_client_secret),
        dev_login=(settings.environment == "development"),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new account with email and password",
)
async def register(
    payload: RegisterRequest,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    """Register a new local user with a salted PBKDF2 password hash and issue a JWT."""
    normalized_email = payload.email.strip().lower()
    if "@" not in normalized_email or "." not in normalized_email.split("@")[-1]:
        raise RecallError(
            code="INVALID_EMAIL",
            message="Please enter a valid email address.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    async with AsyncSession(engine, expire_on_commit=False) as db:
        stmt = select(User).where(
            User.oauth_provider == "local", User.email == normalized_email
        )
        existing = (await db.exec(stmt)).first()
        if existing is not None:
            raise RecallError(
                code="EMAIL_ALREADY_REGISTERED",
                message="An account with this email already exists. Please sign in.",
                status_code=status.HTTP_409_CONFLICT,
            )

        user = User(
            email=normalized_email,
            name=payload.name.strip(),
            password_hash=hash_password(payload.password),
            role="user",
            oauth_provider="local",
            oauth_sub=normalized_email,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    token = create_access_token(user.id, settings, role=user.role)
    return TokenResponse(access_token=token, user=_to_user_profile(user, settings))


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Sign in with email and password",
)
async def login(
    payload: LoginRequest,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> TokenResponse:
    """Authenticate an email/password user and return a signed JWT."""
    normalized_email = payload.email.strip().lower()
    async with AsyncSession(engine, expire_on_commit=False) as db:
        stmt = select(User).where(
            User.oauth_provider == "local", User.email == normalized_email
        )
        user = (await db.exec(stmt)).first()

    if user is None or not user.password_hash or not verify_password(
        payload.password, user.password_hash
    ):
        raise RecallError(
            code="INVALID_CREDENTIALS",
            message="Incorrect email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = create_access_token(user.id, settings, role=user.role)
    return TokenResponse(access_token=token, user=_to_user_profile(user, settings))


def _oauth_callback_url(provider: str, settings: Settings) -> str:
    """Build the canonical OAuth callback URL matching frontend_url."""
    base = settings.frontend_url.rstrip("/")
    return f"{base}{settings.api_v1_prefix}/auth/{provider}/callback"


async def _fetch_github_email(client: httpx.AsyncClient, access_token: str, profile: dict) -> str:
    """Return the user's GitHub email, querying /user/emails if profile email is private."""
    direct = profile.get("email")
    if direct:
        return str(direct)

    resp = await client.get(
        "https://api.github.com/user/emails",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if resp.status_code == 200:
        emails = resp.json()
        for entry in emails:
            if entry.get("primary") and entry.get("verified") and entry.get("email"):
                return str(entry["email"])
        for entry in emails:
            if entry.get("email"):
                return str(entry["email"])

    return f"{profile.get('login', 'user')}@github.local"


@router.get("/google/login", summary="Redirect to Google OAuth consent screen")
async def google_login(
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Start Google OAuth2 authorization code flow with CSRF state."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="Google OAuth is not configured on this server.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    callback_url = _oauth_callback_url("google", settings)
    state = create_oauth_state("google", settings)
    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "state": state,
        }
    )
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/google/callback", name="google_callback", summary="Handle Google OAuth callback")
async def google_callback(
    code: str,
    state: str | None = None,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Verify state, exchange Google auth code, issue JWT, and redirect to frontend."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="Google OAuth is not configured.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    verify_oauth_state(state, "google", settings)

    callback_url = _oauth_callback_url("google", settings)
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
            return RedirectResponse(
                f"{settings.frontend_url}/auth/callback?error=Google+sign-in+failed"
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
    jwt_token = create_access_token(user.id, settings, role=user.role)
    return RedirectResponse(f"{settings.frontend_url}/auth/callback?token={jwt_token}")


@router.get("/github/login", summary="Redirect to GitHub OAuth consent screen")
async def github_login(
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Start GitHub OAuth2 authorization code flow with CSRF state."""
    if not settings.github_client_id or not settings.github_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="GitHub OAuth is not configured on this server.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    callback_url = _oauth_callback_url("github", settings)
    state = create_oauth_state("github", settings)
    params = urlencode(
        {
            "client_id": settings.github_client_id,
            "redirect_uri": callback_url,
            "scope": "read:user user:email",
            "state": state,
        }
    )
    return RedirectResponse(f"https://github.com/login/oauth/authorize?{params}")


@router.get("/github/callback", name="github_callback", summary="Handle GitHub OAuth callback")
async def github_callback(
    code: str,
    state: str | None = None,
    engine: AsyncEngine = Depends(get_db_engine),
    settings: Settings = Depends(get_app_settings),
) -> RedirectResponse:
    """Verify state, exchange GitHub auth code, issue JWT, and redirect to frontend."""
    if not settings.github_client_id or not settings.github_client_secret:
        raise RecallError(
            code="OAUTH_NOT_CONFIGURED",
            message="GitHub OAuth is not configured.",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
        )
    verify_oauth_state(state, "github", settings)

    callback_url = _oauth_callback_url("github", settings)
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
            return RedirectResponse(
                f"{settings.frontend_url}/auth/callback?error=GitHub+sign-in+failed"
            )
        user_resp = await client.get(
            "https://api.github.com/user",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        profile = user_resp.json()
        email = await _fetch_github_email(client, access_token, profile)

    user = await _upsert_oauth_user(
        engine=engine,
        provider="github",
        sub=str(profile["id"]),
        email=email,
        name=str(profile.get("name") or profile.get("login", "GitHub User")),
        avatar_url=profile.get("avatar_url"),
    )
    jwt_token = create_access_token(user.id, settings, role=user.role)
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
    token = create_access_token(user.id, settings, role=user.role)
    return TokenResponse(access_token=token, user=_to_user_profile(user, settings))


@router.get("/me", response_model=UserProfileResponse, summary="Get current user profile")
async def get_me(
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    """Return the authenticated user's profile and remaining free-tier demo quota."""
    return _to_user_profile(user, settings)
