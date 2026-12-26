"""Google & Microsoft OAuth 2.0 / OpenID Connect verification service.

Supports:
- Authorization Code + PKCE + signed HS256 state + nonce (recommended server-side flow)
- Direct verified OIDC ID token verification (POST /api/auth/google & /api/auth/microsoft)

Security guarantees:
- Cryptographically verifies RS256 ID token signatures against official provider JWKS.
- Validates issuer (iss), audience (aud), expiry (exp), and nonce (when provided).
- Enforces email_verified before linking to an existing email/password account.
- Never trusts identity fields sent directly from the browser without provider verification.
- Never hardcodes or logs OAuth client secrets.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException, status
import httpx
import jwt
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import OAuthAccount, User, UserProfile
from app.schemas.auth import AuthResponse, OAuthVerifyRequest
from app.security.dependencies import get_user_token_version
from app.security.jwt_auth import create_access_token
from app.security.password import hash_password
from app.services.auth_service import build_user_response

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")

_jwks_clients: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    client = _jwks_clients.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)
        _jwks_clients[jwks_url] = client
    return client


def _ms_tenant() -> str:
    return (get_settings().microsoft_tenant_id or "common").strip() or "common"


def _ms_auth_url() -> str:
    return f"https://login.microsoftonline.com/{_ms_tenant()}/oauth2/v2.0/authorize"


def _ms_token_url() -> str:
    return f"https://login.microsoftonline.com/{_ms_tenant()}/oauth2/v2.0/token"


def _ms_jwks_url() -> str:
    return f"https://login.microsoftonline.com/{_ms_tenant()}/discovery/v2.0/keys"


def is_google_configured() -> bool:
    s = get_settings()
    return bool(s.google_client_id.strip() and s.google_client_secret.strip())


def is_microsoft_configured() -> bool:
    s = get_settings()
    return bool(s.microsoft_client_id.strip() and s.microsoft_client_secret.strip())


def _allowed_redirect_uris(provider: str) -> set[str]:
    """Build strict allow-list of OAuth redirect URIs to prevent spoofing/open redirects."""
    s = get_settings()
    allowed: set[str] = set()
    if provider == "google" and s.google_redirect_uri.strip():
        allowed.add(s.google_redirect_uri.strip())
    if provider == "microsoft" and s.microsoft_redirect_uri.strip():
        allowed.add(s.microsoft_redirect_uri.strip())
    if s.public_base_url.strip():
        allowed.add(
            f"{s.public_base_url.strip().rstrip('/')}/api/auth/oauth/{provider}/callback"
        )
    if s.render_external_hostname.strip():
        allowed.add(
            f"https://{s.render_external_hostname.strip()}/api/auth/oauth/{provider}/callback"
        )
    return allowed


def _default_redirect_uri(provider: str) -> str:
    s = get_settings()
    if provider == "google" and s.google_redirect_uri.strip():
        return s.google_redirect_uri.strip()
    if provider == "microsoft" and s.microsoft_redirect_uri.strip():
        return s.microsoft_redirect_uri.strip()
    if s.public_base_url.strip():
        return f"{s.public_base_url.strip().rstrip('/')}/api/auth/oauth/{provider}/callback"
    if s.render_external_hostname.strip():
        return f"https://{s.render_external_hostname.strip()}/api/auth/oauth/{provider}/callback"
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"{provider.title()} redirect URI is not configured.",
    )


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def create_oauth_state_token(*, provider: str, nonce: str, code_verifier: str, redirect_uri: str) -> str:
    """Create a short-lived signed JWT encapsulating OAuth state, nonce, and PKCE verifier."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "type": "oauth_state",
        "provider": provider,
        "nonce": nonce,
        "cv": code_verifier,
        "ru": redirect_uri,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    return jwt.encode(payload, settings.effective_jwt_secret, algorithm=settings.jwt_algorithm)


def decode_oauth_state_token(state: str, expected_provider: str) -> dict[str, Any]:
    """Verify signed OAuth state JWT and provider binding."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            state,
            settings.effective_jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["type", "provider", "nonce", "cv", "ru", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state. Please try signing in again.",
        ) from exc
    if payload.get("type") != "oauth_state" or payload.get("provider") != expected_provider:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state mismatch. Please retry authentication.",
        )
    return payload


def build_authorization_url(provider: str) -> str:
    """Build official Google or Microsoft OAuth 2.0 authorization URL with PKCE + state + nonce."""
    s = get_settings()
    if provider == "google":
        if not is_google_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google OAuth is not configured on this server.",
            )
        redirect_uri = _default_redirect_uri("google")
        nonce = secrets.token_urlsafe(24)
        verifier, challenge = _pkce_pair()
        state = create_oauth_state_token(
            provider="google",
            nonce=nonce,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
        )
        params = {
            "client_id": s.google_client_id.strip(),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    if provider == "microsoft":
        if not is_microsoft_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Microsoft OAuth is not configured on this server.",
            )
        redirect_uri = _default_redirect_uri("microsoft")
        nonce = secrets.token_urlsafe(24)
        verifier, challenge = _pkce_pair()
        state = create_oauth_state_token(
            provider="microsoft",
            nonce=nonce,
            code_verifier=verifier,
            redirect_uri=redirect_uri,
        )
        params = {
            "client_id": s.microsoft_client_id.strip(),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": "openid email profile User.Read",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{_ms_auth_url()}?{urlencode(params)}"

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown OAuth provider.")


@dataclass(frozen=True)
class VerifiedOAuthIdentity:
    provider: str
    provider_user_id: str
    email: str
    email_verified: bool
    name: str
    avatar_url: str | None = None


def verify_google_id_token(id_token: str, *, expected_nonce: str | None = None) -> VerifiedOAuthIdentity:
    """Cryptographically verify a Google OIDC ID token using Google's JWKS."""
    s = get_settings()
    if not s.google_client_id.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth is not configured on this server.",
        )
    try:
        signing_key = _get_jwks_client(GOOGLE_JWKS_URL).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=s.google_client_id.strip(),
            options={"require": ["sub", "iss", "aud", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google ID token.",
        ) from exc

    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Untrusted Google token issuer.",
        )
    if expected_nonce and claims.get("nonce") != expected_nonce:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google OIDC nonce validation failed.",
        )
    email = str(claims.get("email") or "").strip().lower()
    email_verified = bool(claims.get("email_verified"))
    if not email or not email_verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account must have a verified email address.",
        )

    return VerifiedOAuthIdentity(
        provider="google",
        provider_user_id=str(claims["sub"]),
        email=email,
        email_verified=True,
        name=str(claims.get("name") or email.split("@")[0]).strip()[:120],
        avatar_url=(str(claims["picture"])[:1024] if claims.get("picture") else None),
    )


def verify_microsoft_id_token(id_token: str, *, expected_nonce: str | None = None) -> VerifiedOAuthIdentity:
    """Cryptographically verify a Microsoft Entra v2.0 OIDC ID token."""
    s = get_settings()
    if not s.microsoft_client_id.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Microsoft OAuth is not configured on this server.",
        )
    try:
        signing_key = _get_jwks_client(_ms_jwks_url()).get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=s.microsoft_client_id.strip(),
            options={"require": ["sub", "iss", "aud", "exp", "tid"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Microsoft ID token.",
        ) from exc

    tid = str(claims["tid"])
    expected_issuer = f"https://login.microsoftonline.com/{tid}/v2.0"
    configured_tenant = _ms_tenant().lower()
    if claims.get("iss") != expected_issuer:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Untrusted Microsoft token issuer.",
        )
    if configured_tenant not in {"common", "organizations", "consumers"} and tid.lower() != configured_tenant:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Microsoft account tenant is not authorized.",
        )
    if expected_nonce and claims.get("nonce") != expected_nonce:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Microsoft OIDC nonce validation failed.",
        )

    email = str(claims.get("email") or claims.get("preferred_username") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Microsoft account did not provide a valid email address.",
        )

    # nOAuth protection: never trust explicitly unverified email or domain claims.
    if claims.get("email_verified") is False or claims.get("xms_edov") is False:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Microsoft account email address is not verified.",
        )

    msa_consumer_tenant = "9188040d-6c67-4c5b-b112-36a304b66dad"
    is_verified = (
        tid.lower() == msa_consumer_tenant
        or claims.get("xms_edov") is True
        or claims.get("email_verified") is True
    )

    return VerifiedOAuthIdentity(
        provider="microsoft",
        provider_user_id=str(claims.get("oid") or claims["sub"]),
        email=email,
        email_verified=is_verified,
        name=str(claims.get("name") or email.split("@")[0]).strip()[:120],
        avatar_url=None,
    )


def exchange_authorization_code(
    provider: str,
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str | None = None,
) -> str:
    """Exchange OAuth authorization code at the provider's official token endpoint."""
    s = get_settings()
    if provider == "google":
        if not is_google_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google OAuth is not configured on this server.",
            )
        token_url = GOOGLE_TOKEN_URL
        data = {
            "client_id": s.google_client_id.strip(),
            "client_secret": s.google_client_secret.strip(),
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
    elif provider == "microsoft":
        if not is_microsoft_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Microsoft OAuth is not configured on this server.",
            )
        token_url = _ms_token_url()
        data = {
            "client_id": s.microsoft_client_id.strip(),
            "client_secret": s.microsoft_client_secret.strip(),
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
            "scope": "openid email profile User.Read",
        }
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider.")

    if code_verifier:
        data["code_verifier"] = code_verifier

    try:
        resp = httpx.post(token_url, data=data, timeout=15.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to contact {provider.title()} authentication service.",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"{provider.title()} authorization code exchange failed.",
        )
    token_data = resp.json()
    id_token = token_data.get("id_token")
    if not id_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"{provider.title()} did not return an ID token.",
        )
    return str(id_token)


def upsert_oauth_user(db: Session, identity: VerifiedOAuthIdentity) -> AuthResponse:
    """Create or safely link a Twiggy account from a verified OIDC identity."""
    link = db.scalar(
        select(OAuthAccount).where(
            OAuthAccount.provider == identity.provider,
            OAuthAccount.provider_user_id == identity.provider_user_id,
        )
    )
    if link is not None:
        user = db.scalar(
            select(User).options(joinedload(User.profile)).where(User.id == link.user_id)
        )
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Linked user not found.")
        link.provider_email = identity.email
        if identity.avatar_url:
            link.avatar_url = identity.avatar_url
        db.commit()
    else:
        # Check for existing account with the same verified email (prevents duplicate accounts).
        # Never link or create from an unverified email claim (nOAuth / takeover prevention).
        if not identity.email_verified:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email address must be verified by the identity provider before linking or creating an account.",
            )
        user = db.scalar(
            select(User).options(joinedload(User.profile)).where(User.email == identity.email)
        )
        if user is None:
            random_pw = secrets.token_urlsafe(40)
            user = User(
                name=identity.name,
                email=identity.email,
                hashed_password=hash_password(random_pw),
                is_eval_user=False,
            )
            user.profile = UserProfile(
                address="",
                city="Chennai",
                diet="veg",
                allergens=[],
                default_budget=None,
            )
            db.add(user)
            db.flush()

        db.add(
            OAuthAccount(
                user_id=user.id,
                provider=identity.provider,
                provider_user_id=identity.provider_user_id,
                provider_email=identity.email,
                avatar_url=identity.avatar_url,
            )
        )
        db.commit()
        user = db.scalar(
            select(User).options(joinedload(User.profile)).where(User.id == user.id)
        )
        assert user is not None

    token = create_access_token(
        user_id=user.id,
        email=user.email,
        is_eval_user=user.is_eval_user,
        token_version=get_user_token_version(db, user.id),
    )
    return AuthResponse(token=token, user=build_user_response(user))


def authenticate_oauth_request(
    db: Session,
    provider: str,
    payload: OAuthVerifyRequest,
) -> AuthResponse:
    """Authenticate via POST /api/auth/google or /api/auth/microsoft."""
    id_token = payload.id_token
    if not id_token and payload.code:
        if payload.redirect_uri:
            allowed = _allowed_redirect_uris(provider)
            if payload.redirect_uri.strip() not in allowed:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Untrusted OAuth redirect URI.",
                )
            redirect_uri = payload.redirect_uri.strip()
        else:
            redirect_uri = _default_redirect_uri(provider)
        id_token = exchange_authorization_code(
            provider,
            code=payload.code,
            redirect_uri=redirect_uri,
            code_verifier=payload.code_verifier,
        )
    if not id_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either a verified id_token or an authorization code.",
        )

    identity = (
        verify_google_id_token(id_token, expected_nonce=payload.nonce)
        if provider == "google"
        else verify_microsoft_id_token(id_token, expected_nonce=payload.nonce)
    )
    return upsert_oauth_user(db, identity)
