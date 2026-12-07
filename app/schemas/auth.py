"""Authentication, OAuth provider status, and user profile schemas."""

from pydantic import BaseModel, Field


class AuthProvidersResponse(BaseModel):
    """Reports which login methods are enabled on this backend instance."""

    email_password: bool = True
    google: bool
    github: bool
    dev_login: bool


class UserProfileResponse(BaseModel):
    """Public profile and remaining daily free-tier demo quota for a user."""

    id: str
    email: str
    name: str
    role: str
    avatar_url: str | None = None
    oauth_provider: str
    daily_demo_calls: int
    free_tier_daily_limit: int
    demo_calls_remaining: int


class TokenResponse(BaseModel):
    """JWT access token and user profile returned after login or registration."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class RegisterRequest(BaseModel):
    """Payload for creating a new email and password account."""

    email: str = Field(min_length=5, max_length=200)
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    """Payload for signing in with email and password."""

    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=1, max_length=128)


class DevLoginRequest(BaseModel):
    """Development-only login payload when OAuth credentials are not configured."""

    email: str = "student@recall.local"
    name: str = "Recall Student"
