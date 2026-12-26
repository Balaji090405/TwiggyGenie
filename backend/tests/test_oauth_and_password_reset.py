"""Automated tests for Google & Microsoft OAuth verification, linking, and password reset."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import OAuthAccount, PasswordResetToken, User
from app.services.oauth_service import (
    VerifiedOAuthIdentity,
    create_oauth_state_token,
    decode_oauth_state_token,
)
from app.services.password_reset_service import hash_reset_token


def test_auth_providers_status_endpoint(client: TestClient) -> None:
    resp = client.get("/api/auth/providers")
    assert resp.status_code == 200
    data = resp.json()
    assert {"google", "microsoft", "email_reset"} <= set(data.keys())
    assert "client_secret" not in str(data).lower()
    assert "smtp_password" not in str(data).lower()


def test_oauth_state_token_binding_and_tamper_rejection() -> None:
    state = create_oauth_state_token(
        provider="google",
        nonce="nonce-123",
        code_verifier="verifier-xyz",
        redirect_uri="https://example.com/api/auth/oauth/google/callback",
    )
    decoded = decode_oauth_state_token(state, "google")
    assert decoded["nonce"] == "nonce-123"
    assert decoded["cv"] == "verifier-xyz"

    # Cross-provider replay must fail
    try:
        decode_oauth_state_token(state, "microsoft")
        raise AssertionError("Expected cross-provider state rejection")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 400


def test_google_signup_login_and_duplicate_email_linking(
    client: TestClient,
    db: Session,
) -> None:
    # 1. Existing email/password signup
    pw_signup = client.post(
        "/api/auth/signup",
        json={
            "name": "Priya",
            "email": "priya@example.com",
            "password": "Password123!",
            "city": "Bengaluru",
            "diet": "jain",
            "allergens": ["peanut"],
            "default_budget": 450,
        },
    )
    assert pw_signup.status_code == 201

    google_existing_id = VerifiedOAuthIdentity(
        provider="google",
        provider_user_id="google-sub-priya",
        email="priya@example.com",
        email_verified=True,
        name="Priya G",
        avatar_url="https://example.com/priya.png",
    )

    # 2. Linking verified Google account preserves existing profile & prevents duplicate users
    with patch("app.services.oauth_service.verify_google_id_token", return_value=google_existing_id):
        g_login = client.post("/api/auth/google", json={"id_token": "fake.jwt.token-value"})
    assert g_login.status_code == 200, g_login.text
    g_data = g_login.json()
    assert g_data["user"]["email"] == "priya@example.com"
    assert g_data["user"]["profile"]["city"] == "Bengaluru"
    assert g_data["user"]["profile"]["diet"] == "jain"
    assert g_data["user"]["profile"]["allergens"] == ["peanut"]
    assert db.scalar(select(func.count(User.id)).where(User.email == "priya@example.com")) == 1
    assert db.scalar(select(func.count(OAuthAccount.id)).where(OAuthAccount.provider == "google")) == 1

    # 3. Brand new Google account registration
    google_new_id = VerifiedOAuthIdentity(
        provider="google",
        provider_user_id="google-sub-newuser",
        email="new.google@example.com",
        email_verified=True,
        name="New Google User",
        avatar_url="https://example.com/new.png",
    )
    with patch("app.services.oauth_service.verify_google_id_token", return_value=google_new_id):
        g_reg = client.post("/api/auth/google", json={"id_token": "fake.jwt.token-new"})
    assert g_reg.status_code == 200
    assert g_reg.json()["user"]["email"] == "new.google@example.com"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {g_reg.json()['token']}"})
    assert me.status_code == 200


def test_microsoft_signup_login_and_duplicate_prevention(
    client: TestClient,
    db: Session,
) -> None:
    ms_identity = VerifiedOAuthIdentity(
        provider="microsoft",
        provider_user_id="ms-oid-12345",
        email="arjun@outlook.com",
        email_verified=True,
        name="Arjun MS",
    )
    with patch("app.services.oauth_service.verify_microsoft_id_token", return_value=ms_identity):
        r1 = client.post("/api/auth/microsoft", json={"id_token": "ms.fake.idtoken-1"})
        r2 = client.post("/api/auth/microsoft", json={"id_token": "ms.fake.idtoken-2"})
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["user"]["id"] == r2.json()["user"]["id"]
    assert db.scalar(select(func.count(User.id)).where(User.email == "arjun@outlook.com")) == 1
    assert db.scalar(select(func.count(OAuthAccount.id)).where(OAuthAccount.provider == "microsoft")) == 1


def test_oauth_callback_cancel_and_missing_config(client: TestClient) -> None:
    # Cancelled consent redirects cleanly back to frontend with auth_error
    cancel = client.get(
        "/api/auth/oauth/google/callback?error=access_denied",
        follow_redirects=False,
    )
    assert cancel.status_code in (302, 307)
    assert "auth_error=" in cancel.headers["location"]

    # Unconfigured provider returns clean 503 on /start (never fakes login)
    start = client.get("/api/auth/oauth/google/start", follow_redirects=False)
    assert start.status_code == 503


def test_forgot_and_reset_password_full_security_lifecycle(
    client: TestClient,
    db: Session,
) -> None:
    signup = client.post(
        "/api/auth/signup",
        json={
            "name": "Meera",
            "email": "meera@example.com",
            "password": "OldPassword1!",
            "city": "Chennai",
            "diet": "veg",
        },
    )
    assert signup.status_code == 201

    captured_urls: list[str] = []

    def _capture_email(*, to_email: str, recipient_name: str, reset_url: str, expires_minutes: int) -> bool:
        captured_urls.append(reset_url)
        return True

    # 1. Unknown email returns IDENTICAL generic response (anti-enumeration)
    unknown = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    with patch("app.services.password_reset_service.send_password_reset_email", side_effect=_capture_email):
        known = client.post("/api/auth/forgot-password", json={"email": "meera@example.com"})
    assert unknown.status_code == 200
    assert known.status_code == 200
    assert unknown.json()["message"] == known.json()["message"]
    assert "token" not in known.json()
    assert len(captured_urls) == 1
    raw_token = captured_urls[0].split("token=", 1)[1]

    # Verify only SHA-256 hash stored (never raw token)
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_reset_token(raw_token)))
    assert row is not None
    assert row.token_hash != raw_token

    # 2. Password mismatch rejected (400)
    mismatch = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword2!",
            "confirm_password": "DifferentPassword2!",
        },
    )
    assert mismatch.status_code == 400

    # 3. Weak password rejected (422)
    weak = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "onlyletters",
            "confirm_password": "onlyletters",
        },
    )
    assert weak.status_code == 422

    # 4. Invalid token rejected (400)
    bad_tok = client.post(
        "/api/auth/reset-password",
        json={
            "token": "invalid-reset-token-1234567890",
            "new_password": "NewPassword2!",
            "confirm_password": "NewPassword2!",
        },
    )
    assert bad_tok.status_code == 400

    # 5. Valid reset succeeds, invalidates token, updates Argon2id hash
    ok = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword2!",
            "confirm_password": "NewPassword2!",
        },
    )
    assert ok.status_code == 200

    # Old password fails, new password works
    assert client.post("/api/auth/login", json={"email": "meera@example.com", "password": "OldPassword1!"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "meera@example.com", "password": "NewPassword2!"}).status_code == 200

    # 6. Reused token rejected (409)
    reuse = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "AnotherPassword3!",
            "confirm_password": "AnotherPassword3!",
        },
    )
    assert reuse.status_code == 409

    # 7. Expired token rejected (409)
    with patch("app.services.password_reset_service.send_password_reset_email", side_effect=_capture_email):
        client.post("/api/auth/forgot-password", json={"email": "meera@example.com"})
    raw_token_2 = captured_urls[1].split("token=", 1)[1]
    row2 = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_reset_token(raw_token_2)))
    assert row2 is not None
    row2.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.commit()

    expired = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token_2,
            "new_password": "AnotherPassword3!",
            "confirm_password": "AnotherPassword3!",
        },
    )
    assert expired.status_code == 409

    # 8. Invalid email format rejected on forgot-password (422)
    assert client.post("/api/auth/forgot-password", json={"email": "not-an-email"}).status_code == 422


def test_password_reset_revokes_previous_jwt_sessions(
    client: TestClient,
    db: Session,
) -> None:
    signup = client.post(
        "/api/auth/signup",
        json={
            "name": "Karthik",
            "email": "karthik@example.com",
            "password": "OldPassword1!",
            "city": "Chennai",
            "diet": "veg",
        },
    )
    assert signup.status_code == 201
    old_token = signup.json()["token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code == 200

    captured_urls: list[str] = []

    def _capture_email(*, to_email: str, recipient_name: str, reset_url: str, expires_minutes: int) -> bool:
        captured_urls.append(reset_url)
        return True

    with patch("app.services.password_reset_service.send_password_reset_email", side_effect=_capture_email):
        client.post("/api/auth/forgot-password", json={"email": "karthik@example.com"})
    raw_token = captured_urls[0].split("token=", 1)[1]

    reset = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword9!",
            "confirm_password": "NewPassword9!",
        },
    )
    assert reset.status_code == 200

    # Pre-reset JWT must now be rejected (401)
    revoked = client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert revoked.status_code == 401

    # Fresh login after password reset succeeds and new JWT works (200)
    login = client.post(
        "/api/auth/login",
        json={"email": "karthik@example.com", "password": "NewPassword9!"},
    )
    assert login.status_code == 200
    new_token = login.json()["token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200


def test_oauth_rejects_untrusted_redirect_uri_and_unverified_email_link(
    client: TestClient,
) -> None:
    # Arbitrary client-supplied redirect_uri must be rejected (400)
    bad_redirect = client.post(
        "/api/auth/google",
        json={
            "code": "some-auth-code",
            "redirect_uri": "https://evil.example.com/steal",
        },
    )
    assert bad_redirect.status_code == 400
    assert "redirect" in bad_redirect.json()["detail"].lower()

    # Existing password user must never be auto-linked via an unverified email claim (nOAuth prevention)
    pw_user = client.post(
        "/api/auth/signup",
        json={
            "name": "Victim",
            "email": "victim@example.com",
            "password": "SafePassword1!",
            "city": "Chennai",
            "diet": "veg",
        },
    )
    assert pw_user.status_code == 201

    unverified_ms = VerifiedOAuthIdentity(
        provider="microsoft",
        provider_user_id="ms-unverified-oid",
        email="victim@example.com",
        email_verified=False,
        name="Attacker",
    )
    with patch("app.services.oauth_service.verify_microsoft_id_token", return_value=unverified_ms):
        blocked = client.post("/api/auth/microsoft", json={"id_token": "fake.ms.unverified"})
    assert blocked.status_code == 401


def test_forgot_password_rate_limiter_enforces_429() -> None:
    import asyncio
    from app.security.rate_limit import SlidingWindowRateLimiter

    async def _ok_app(scope, receive, send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": b'{"ok":true}'})

    limiter = SlidingWindowRateLimiter(_ok_app, enabled=True)

    async def _send_once(ip: str) -> int:
        statuses: list[int] = []

        async def _recv() -> dict:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def _send(msg: dict) -> None:
            if msg["type"] == "http.response.start":
                statuses.append(msg["status"])

        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/forgot-password",
            "headers": [],
            "client": (ip, 12345),
        }
        await limiter(scope, _recv, _send)
        return statuses[0]

    async def _run() -> list[int]:
        return [await _send_once("203.0.113.10") for _ in range(6)]

    codes = asyncio.run(_run())
    assert codes[:5] == [200, 200, 200, 200, 200]
    assert codes[5] == 429
