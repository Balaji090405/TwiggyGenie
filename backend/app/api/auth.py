"""Authentication and user profile API routes."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User
from app.schemas.auth import (
    AuthProvidersResponse,
    AuthResponse,
    ForgotPasswordRequest,
    GenericMessageResponse,
    LoginRequest,
    OAuthVerifyRequest,
    ProfileUpdateRequest,
    ResetPasswordRequest,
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
from app.services.email_service import is_smtp_configured
from app.services.memory_service import build_user_preference_memory
from app.services.oauth_service import (
    authenticate_oauth_request,
    build_authorization_url,
    decode_oauth_state_token,
    exchange_authorization_code,
    is_google_configured,
    is_microsoft_configured,
    upsert_oauth_user,
    verify_google_id_token,
    verify_microsoft_id_token,
)
from app.services.password_reset_service import (
    request_password_reset,
    reset_password_with_token,
)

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
    "/providers",
    response_model=AuthProvidersResponse,
    summary="Report which OAuth and email password-reset providers are configured",
)
def read_auth_providers() -> AuthProvidersResponse:
    settings = get_settings()
    google_ok = is_google_configured()
    return AuthProvidersResponse(
        google=google_ok,
        microsoft=is_microsoft_configured(),
        email_reset=is_smtp_configured(),
        google_client_id=(settings.google_client_id.strip() if google_ok else None),
    )


@auth_router.post(
    "/google",
    response_model=AuthResponse,
    summary="Authenticate or register with a verified Google OIDC ID token or code",
)
def google_auth(
    payload: OAuthVerifyRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    return authenticate_oauth_request(db, "google", payload)


@auth_router.post(
    "/microsoft",
    response_model=AuthResponse,
    summary="Authenticate or register with a verified Microsoft OIDC ID token or code",
)
def microsoft_auth(
    payload: OAuthVerifyRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    return authenticate_oauth_request(db, "microsoft", payload)


@auth_router.get(
    "/oauth/{provider}/start",
    summary="Redirect to Google or Microsoft official OAuth 2.0 consent page",
)
def oauth_start(provider: str) -> RedirectResponse:
    if provider not in {"google", "microsoft"}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider.")
    auth_url = build_authorization_url(provider)
    return RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)


@auth_router.get(
    "/oauth/{provider}/callback",
    summary="Handle official OAuth 2.0 callback, verify ID token, redirect to frontend",
)
def oauth_callback(
    provider: str,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    allowed_origins = get_settings().allowed_origins
    if not allowed_origins or allowed_origins[0].strip() == "*":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Frontend redirect origin is not configured.",
        )
    frontend_base = allowed_origins[0].rstrip("/")
    if provider not in {"google", "microsoft"}:
        return RedirectResponse(url=f"{frontend_base}/?auth_error={quote('Unsupported sign-in provider.')}")
    if error:
        msg = "Sign-in was cancelled." if error == "access_denied" else (error_description or "Authentication failed.")
        return RedirectResponse(url=f"{frontend_base}/?auth_error={quote(msg[:180])}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_base}/?auth_error={quote('Incomplete authentication response.')}")

    try:
        state_data = decode_oauth_state_token(state, provider)
        id_token = exchange_authorization_code(
            provider,
            code=code,
            redirect_uri=str(state_data["ru"]),
            code_verifier=str(state_data["cv"]),
        )
        identity = (
            verify_google_id_token(id_token, expected_nonce=str(state_data["nonce"]))
            if provider == "google"
            else verify_microsoft_id_token(id_token, expected_nonce=str(state_data["nonce"]))
        )
        auth_resp = upsert_oauth_user(db, identity)
        # Deliver JWT in URL fragment (#oauth_token=...) so it never hits server logs or Referer headers.
        return RedirectResponse(
            url=f"{frontend_base}/#oauth_token={quote(auth_resp.token)}",
            status_code=status.HTTP_302_FOUND,
        )
    except HTTPException as exc:
        return RedirectResponse(url=f"{frontend_base}/?auth_error={quote(str(exc.detail)[:180])}")


@auth_router.post(
    "/forgot-password",
    response_model=GenericMessageResponse,
    summary="Request a single-use password reset link (never reveals account existence)",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    message = request_password_reset(db, email=payload.email)
    return GenericMessageResponse(message=message)


@auth_router.post(
    "/reset-password",
    response_model=GenericMessageResponse,
    summary="Reset password using a valid single-use reset token",
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    message = reset_password_with_token(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        confirm_password=payload.confirm_password,
    )
    return GenericMessageResponse(message=message)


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
