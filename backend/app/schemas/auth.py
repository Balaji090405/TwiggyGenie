"""Authentication, user profile, and evaluation token schemas."""

from datetime import datetime
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DietType

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL_RE.match(email):
        raise ValueError("Invalid email address format.")
    return email


def _normalize_allergen_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in values:
        normalized = item.strip().lower()
        if normalized and normalized not in seen:
            seen.add(normalized)
            cleaned.append(normalized)
    return cleaned


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    address: str = Field(default="", max_length=500)
    city: str = Field(default="", max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, ge=0)

    @field_validator("name", "address", "city")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("allergens")
    @classmethod
    def _clean_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergen_list(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    name: str
    email: str
    address: str
    city: str
    latitude: float | None = None
    longitude: float | None = None
    diet: DietType
    allergens: list[str]
    default_budget: float | None = None
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, ge=0)

    @field_validator("name", "address", "city")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("allergens")
    @classmethod
    def _clean_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _normalize_allergen_list(value)


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    is_eval_user: bool
    created_at: datetime
    profile: UserProfileResponse


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user: UserResponse


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="", max_length=120)
    budget: float | None = Field(default=None, ge=0)

    @field_validator("city")
    @classmethod
    def _strip_city(cls, value: str) -> str:
        return value.strip()

    @field_validator("allergens")
    @classmethod
    def _clean_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergen_list(value)


class EvalTokenResponse(BaseModel):
    token: str


class AuthProvidersResponse(BaseModel):
    google: bool
    microsoft: bool
    email_reset: bool
    google_client_id: str | None = None


class OAuthVerifyRequest(BaseModel):
    """Verify a provider OIDC ID token or exchange an authorization code server-side."""

    model_config = ConfigDict(extra="forbid")

    id_token: str | None = Field(default=None, min_length=10, max_length=8192)
    code: str | None = Field(default=None, min_length=4, max_length=2048)
    redirect_uri: str | None = Field(default=None, max_length=512)
    code_verifier: str | None = Field(default=None, max_length=256)
    nonce: str | None = Field(default=None, max_length=256)


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _check_strength(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class GenericMessageResponse(BaseModel):
    message: str
