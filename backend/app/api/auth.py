"""Authentication and user profile API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
    UserResponse,
)
from app.security.dependencies import get_current_user
from app.services.auth_service import (
    build_profile_response,
    build_user_response,
    login_user,
    signup_user,
    update_user_profile,
)
from app.services.memory_service import build_user_preference_memory

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
profile_router = APIRouter(prefix="/api/profile", tags=["profile"])


@auth_router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return signup_user(db, payload)


@auth_router.post(
    "/login",
    response_model=AuthResponse,
    summary="Authenticate and obtain a JWT bearer token",
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return login_user(db, payload)


@auth_router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the authenticated user and profile",
)
def read_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return build_user_response(current_user)


@profile_router.get(
    "",
    response_model=UserProfileResponse,
    summary="Get the authenticated user's profile",
)
def read_profile(
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    return build_profile_response(current_user)


@profile_router.put(
    "",
    response_model=UserProfileResponse,
    summary="Update the authenticated user's profile",
)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    return update_user_profile(db, current_user, payload)


@profile_router.get(
    "/memory",
    summary="Get per-user preference memory derived from real past orders",
)
def read_preference_memory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return build_user_preference_memory(db, current_user)
