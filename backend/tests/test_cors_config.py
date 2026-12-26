"""Regression tests for explicit production & local CORS configuration."""

from fastapi.testclient import TestClient


def test_cors_allows_vercel_and_localhost_and_blocks_unknown_origin(
    client: TestClient,
) -> None:
    prod_origin = "https://twiggy-genie-sooty-gamma.vercel.app"
    deploy_origin = "https://twiggy-genie-76tetnuvk-dev-9aca.vercel.app"
    local_origin = "http://localhost:3000"
    evil_origin = "https://evil.example.com"

    # 1. Both primary production and deployment Vercel origins succeed for POST signup
    for origin in (prod_origin, deploy_origin):
        resp_vercel = client.options(
            "/api/auth/signup",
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

    # 3. Unknown origin is rejected (no wildcard or origin reflection)
    resp_evil = client.options(
        "/api/auth/signup",
        headers={
            "Origin": evil_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert resp_evil.status_code == 400
    assert resp_evil.headers.get("access-control-allow-origin") is None
