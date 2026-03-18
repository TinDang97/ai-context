"""Tests for standardized error response envelope (API-03).

Tests:
    5. HTTPException(404) returns {error: "NOT_FOUND", message: "...", detail: null}
    6. HTTPException(401) returns {error: "UNAUTHORIZED", message: "..."}
    7. RequestValidationError returns {error: "VALIDATION_ERROR", message: "...", detail: {...}}
"""
import time

import jwt
import pytest
from httpx import AsyncClient, ASGITransport

from main import app

_TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


def _make_auth_header(*, user_role: str = "agent") -> dict:
    now = int(time.time())
    payload = {
        "sub": "test-user-uuid",
        "email": "test@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "iat": now,
        "exp": now + 3600,
        "app_metadata": {"user_role": user_role},
    }
    token = jwt.encode(payload, _TEST_JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_http_exception_returns_envelope(db_session):
    """HTTPException(404) returns ErrorEnvelope with error=NOT_FOUND, detail=null."""
    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/nonexistent-id/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "NOT_FOUND"
    assert "message" in body
    assert isinstance(body["message"], str)
    assert body.get("detail") is None


@pytest.mark.asyncio
async def test_http_exception_401_returns_unauthorized_envelope():
    """HTTPException(401) returns ErrorEnvelope with error=UNAUTHORIZED."""
    from fastapi import HTTPException
    from fastapi.routing import APIRoute

    # Add a temporary route that raises 401
    @app.get("/test-401-envelope")
    async def _raise_401():
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/test-401-envelope")
    finally:
        # Remove the temporary route
        app.routes[:] = [r for r in app.routes if not (isinstance(r, APIRoute) and r.path == "/test-401-envelope")]

    assert response.status_code == 401
    body = response.json()
    assert body["error"] == "UNAUTHORIZED"
    assert "message" in body


@pytest.mark.asyncio
async def test_validation_error_returns_envelope():
    """Sending invalid query param type returns VALIDATION_ERROR envelope with status 422."""
    # Send invalid limit (string instead of int) to trigger RequestValidationError
    # Auth header required (Phase 25); FastAPI resolves auth before query param validation
    # so an invalid Bearer token triggers 401, but a valid token lets validation run.
    # We provide a valid token so the 422 can be reached.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/conversations?limit=not-a-number", headers=_make_auth_header())

    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    assert "detail" in body
    assert "errors" in body["detail"]
    assert isinstance(body["detail"]["errors"], list)
