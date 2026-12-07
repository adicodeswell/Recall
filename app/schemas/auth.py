"""Authentication, OAuth provider status, and user profile schemas."""

from pydantic import BaseModel


class AuthProvidersResponse(BaseModel):
    """Reports which login methods are enabled on this backend instance."""

    google: bool
    github: bool
    dev_login: bool


class UserProfileResponse(BaseModel):
    """Public profile and remaining daily free-tier demo quota for a user."""

    id: str
    email: str
    name: str
    avatar_url: str | None = None
    oauth_provider: str
    daily_demo_calls: int
    free_tier_daily_limit: int
    demo_calls_remaining: int


class TokenResponse(BaseModel):
    """JWT access token and user profile returned after login."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class DevLoginRequest(BaseModel):
    """Development-only login payload when OAuth credentials are not configured."""

    email: str = "student@recall.local"
    name: str = "Recall Student"
