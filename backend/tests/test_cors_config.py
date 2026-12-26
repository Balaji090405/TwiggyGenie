"""Regression tests for explicit production & local CORS configuration."""

from fastapi.testclient import TestClient


def test_cors_allows_vercel_and_localhost_and_blocks_unknown_origin(
    client: TestClient,
) -> None:
    prod_origin = "https://twiggygeniec-accio.vercel.app"
    preview_origin = "https://twiggy-genie-ripc2hrzm-dev-9aca.vercel.app"
    local_origin = "http://localhost:3000"
    evil_origin = "https://evil.example.com"
    spoof_vercel_origin = "https://twiggy-genie-evil.vercel.app"

    # 1. Active Vercel production and dev-9aca preview origins succeed for login & signup
    for origin in (prod_origin, preview_origin):
        for path in ("/api/auth/login", "/api/auth/signup"):
            resp_vercel = client.options(
                path,
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert resp_vercel.status_code == 200
            assert resp_vercel.headers.get("access-control-allow-origin") == origin
            assert resp_vercel.headers.get("access-control-allow-credentials") == "true"

    # 2. Localhost development origin remains permitted
    resp_local = client.options(
        "/health",
        headers={
            "Origin": local_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp_local.status_code == 200
    assert resp_local.headers.get("access-control-allow-origin") == local_origin

    # 3. Unknown or spoofed Vercel origins are rejected (no wildcard or reflection)
    for blocked in (evil_origin, spoof_vercel_origin):
        resp_evil = client.options(
            "/api/auth/login",
            headers={
                "Origin": blocked,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert resp_evil.status_code == 400
        assert resp_evil.headers.get("access-control-allow-origin") is None
