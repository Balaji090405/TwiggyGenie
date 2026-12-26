"""Bearer JWT authentication ASGI middleware for the /mcp Streamable HTTP endpoint."""

import json

from fastapi import HTTPException
from sqlalchemy import select
from starlette.types import ASGIApp, Receive, Scope, Send

from app.models import User, UserSecurityState
from app.security.jwt_auth import decode_access_token
from mcp_server.context import (
    bind_authenticated_user_id,
    mcp_db_session,
    reset_authenticated_user_id,
)


async def _send_unauthorized(send: Send, detail: str) -> None:
    body = json.dumps({"error": "unauthorized", "detail": detail}).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _extract_bearer_token(scope: Scope) -> str | None:
    for raw_name, raw_value in scope.get("headers", []):
        if raw_name.lower() == b"authorization":
            header = raw_value.decode("latin-1").strip()
            parts = header.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1].strip()
                return token or None
            return None
    return None


class MCPBearerAuthMiddleware:
    """Enforce verified Bearer JWT auth on every HTTP request to /mcp."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow CORS preflight OPTIONS requests through without credentials.
        if scope.get("method", "").upper() == "OPTIONS":
            await self.app(scope, receive, send)
            return

        token = _extract_bearer_token(scope)
        if not token:
            await _send_unauthorized(
                send,
                "Missing Bearer authentication token in Authorization header.",
            )
            return

        try:
            payload = decode_access_token(token)
        except HTTPException as exc:
            await _send_unauthorized(send, str(exc.detail))
            return

        raw_sub = payload.get("sub")
        try:
            user_id = int(str(raw_sub))
        except (TypeError, ValueError):
            await _send_unauthorized(send, "Invalid token subject claim.")
            return

        try:
            token_version = int(payload.get("tv", 0))
        except (TypeError, ValueError):
            await _send_unauthorized(send, "Invalid token version claim.")
            return

        with mcp_db_session() as db:
            exists = db.scalar(select(User.id).where(User.id == user_id))
            if exists is None:
                await _send_unauthorized(
                    send,
                    "Authenticated user no longer exists.",
                )
                return
            current_tv = db.scalar(
                select(UserSecurityState.token_version).where(
                    UserSecurityState.user_id == user_id
                )
            )
            if current_tv is not None and token_version < int(current_tv):
                await _send_unauthorized(
                    send,
                    "Session expired after password change. Please log in again.",
                )
                return

        ctx_token = bind_authenticated_user_id(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_authenticated_user_id(ctx_token)
