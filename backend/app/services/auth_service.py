"""Authentication, user profile, and evaluation token business logic."""

from decimal import Decimal
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import User, UserProfile
from app.schemas.auth import (
    AuthResponse,
    EvalTokenRequest,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
    UserResponse,
)
from app.security.dependencies import get_user_token_version
from app.security.jwt_auth import create_access_token
from app.security.password import hash_password, verify_password
from app.security.policy import normalize_allergens


def build_profile_response(user: User) -> UserProfileResponse:
    """Serialize a User and its UserProfile cleanly."""
    profile = user.profile
    budget_value = (
        float(profile.default_budget) if profile.default_budget is not None else None
    )
    return UserProfileResponse(
        user_id=user.id,
        name=user.name,
        email=user.email,
        address=profile.address,
        city=profile.city,
        latitude=profile.latitude,
        longitude=profile.longitude,
        diet=profile.diet,  # type: ignore[arg-type]
        allergens=list(profile.allergens or []),
        default_budget=budget_value,
        updated_at=profile.updated_at,
    )


def build_user_response(user: User) -> UserResponse:
    """Serialize a User with embedded UserProfile."""
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        is_eval_user=user.is_eval_user,
        created_at=user.created_at,
        profile=build_profile_response(user),
    )


def signup_user(db: Session, payload: SignupRequest) -> AuthResponse:
    """Register a new user account and profile, returning a JWT token."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        name=payload.name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        is_eval_user=False,
    )
    profile = UserProfile(
        address=payload.address,
        city=payload.city,
        latitude=payload.latitude,
        longitude=payload.longitude,
        diet=payload.diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=(
            Decimal(str(payload.default_budget))
            if payload.default_budget is not None
            else None
        ),
    )
    user.profile = profile

    db.add(user)
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        is_eval_user=False,
    )
    return AuthResponse(token=token, user=build_user_response(user))


def login_user(db: Session, payload: LoginRequest) -> AuthResponse:
    """Authenticate an existing user by email and password."""
    user = db.scalar(
        select(User).options(joinedload(User.profile)).where(User.email == payload.email)
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        is_eval_user=user.is_eval_user,
        token_version=get_user_token_version(db, user.id),
    )
    return AuthResponse(token=token, user=build_user_response(user))


def update_user_profile(
    db: Session,
    user: User,
    payload: ProfileUpdateRequest,
) -> UserProfileResponse:
    """Apply validated partial updates to the authenticated user's profile."""
    profile = user.profile
    if payload.name is not None:
        user.name = payload.name
    if payload.address is not None:
        profile.address = payload.address
    if payload.city is not None:
        profile.city = payload.city
    if payload.latitude is not None:
        profile.latitude = payload.latitude
    if payload.longitude is not None:
        profile.longitude = payload.longitude
    if payload.diet is not None:
        profile.diet = payload.diet
    if payload.allergens is not None:
        profile.allergens = normalize_allergens(payload.allergens)
    if "default_budget" in payload.model_fields_set:
        profile.default_budget = (
            Decimal(str(payload.default_budget))
            if payload.default_budget is not None
            else None
        )

    db.add(user)
    db.add(profile)
    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return build_profile_response(user)


def create_eval_user_token(db: Session, payload: EvalTokenRequest) -> str:
    """Create a fresh isolated evaluation user and return its JWT bearer token."""
    unique_id = uuid.uuid4().hex
    email = f"eval-{unique_id}@twiggy.local"
    random_secret = secrets.token_urlsafe(32)

    user = User(
        name=f"Eval User {unique_id[:8]}",
        email=email,
        hashed_password=hash_password(random_secret),
        is_eval_user=True,
    )
    user.profile = UserProfile(
        address="",
        city=payload.city,
        diet=payload.diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=(
            Decimal(str(payload.budget)) if payload.budget is not None else None
        ),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return create_access_token(
        user_id=user.id,
        email=user.email,
        is_eval_user=True,
    )
