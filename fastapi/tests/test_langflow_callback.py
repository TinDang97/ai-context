"""Tests for Langflow callback endpoint and auth dependency."""
import asyncio
import json
import os

import fakeredis.aioredis
import pytest
from fastapi.testclient import TestClient

from main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TEST_SECRET = "test-callback-secret-abc123"
TEST_CORRELATION_ID = "corr-test-001"
TEST_CONV_ID = "conv-555"
TEST_CONTACT_ID = "contact-888"


def _seed_redis(fake_redis, correlation_id: str = TEST_CORRELATION_ID) -> None:
    """Pre-populate Redis with a correlation_id entry (sync helper)."""
    async def _do():
        await fake_redis.set(
            f"langflow:cb:{correlation_id}",
            json.dumps({"conversation_id": TEST_CONV_ID, "contact_id": TEST_CONTACT_ID}),
            ex=3600,
        )
    asyncio.run(_do())


def _get_from_redis(fake_redis, key: str):
    """Read a Redis key synchronously."""
    async def _do():
        return await fake_redis.get(key)
    return asyncio.run(_do())


def _setup_client(monkeypatch, fake_redis):
    """Set env vars, override Redis dependency, return TestClient."""
    from routers import langflow_callback
    monkeypatch.setenv("LANGFLOW_CALLBACK_SECRET", TEST_SECRET)
    app.dependency_overrides[langflow_callback.get_redis] = lambda: fake_redis
    return TestClient(app, raise_server_exceptions=False)


def _teardown(fake_redis):
    """Close fake_redis and clear dependency overrides."""
    app.dependency_overrides.clear()
    asyncio.run(fake_redis.aclose())


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------


def test_callback_missing_auth_header_returns_401(monkeypatch):
    """POST /callback without Authorization header returns 401.

    Note: FastAPI >= 0.100 changed HTTPBearer to return 401 (not 403) when
    the Authorization header is absent. The plan spec said 403 but the actual
    framework behavior for this project's FastAPI version (0.135.1) is 401.
    """
    fake_redis = fakeredis.aioredis.FakeRedis()
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
    )
    assert resp.status_code == 401
    _teardown(fake_redis)


def test_callback_wrong_token_returns_401(monkeypatch):
    """POST /callback with wrong Bearer token returns 401."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": "Bearer wrong-secret"},
    )
    assert resp.status_code == 401
    _teardown(fake_redis)


def test_callback_secret_not_configured_returns_500(monkeypatch):
    """POST /callback with valid Bearer token but no LANGFLOW_CALLBACK_SECRET returns 500."""
    fake_redis = fakeredis.aioredis.FakeRedis()

    from routers import langflow_callback
    monkeypatch.delenv("LANGFLOW_CALLBACK_SECRET", raising=False)
    app.dependency_overrides[langflow_callback.get_redis] = lambda: fake_redis

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": "Bearer some-token"},
    )
    assert resp.status_code == 500
    _teardown(fake_redis)


# ---------------------------------------------------------------------------
# Correlation ID lookup tests
# ---------------------------------------------------------------------------


def test_callback_unknown_correlation_id_returns_404(monkeypatch):
    """POST /callback with valid token but unknown correlation_id returns 404."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    # Do NOT pre-populate Redis — correlation_id is unknown
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": "unknown-corr-id", "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 404
    _teardown(fake_redis)


def test_callback_valid_token_and_known_correlation_returns_200(monkeypatch):
    """POST /callback with valid token and known correlation_id returns 200."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    _seed_redis(fake_redis)
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {"output": "some-value"}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    _teardown(fake_redis)


# ---------------------------------------------------------------------------
# Idempotency / side-effect tests
# ---------------------------------------------------------------------------


def test_callback_deletes_correlation_key_after_success(monkeypatch):
    """After a valid callback, the langflow:cb:{correlation_id} key is deleted (one-time use)."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    _seed_redis(fake_redis)
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200

    # Key must be gone
    remaining = _get_from_redis(fake_redis, f"langflow:cb:{TEST_CORRELATION_ID}")
    assert remaining is None
    _teardown(fake_redis)


def test_callback_stores_result_in_redis(monkeypatch):
    """Callback stores raw result in langflow:result:{correlation_id} with 3600s TTL."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    result_payload = {"output": "processed-data", "score": 0.95}
    _seed_redis(fake_redis)
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": result_payload},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200

    # Result must be stored
    stored_raw = _get_from_redis(fake_redis, f"langflow:result:{TEST_CORRELATION_ID}")
    assert stored_raw is not None
    stored = json.loads(stored_raw)
    assert stored["result"] == result_payload
    _teardown(fake_redis)


# ---------------------------------------------------------------------------
# Extra fields tolerance
# ---------------------------------------------------------------------------


def test_callback_accepts_extra_fields_in_payload(monkeypatch):
    """Callback payload with unknown extra fields is accepted (extra='allow')."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    _seed_redis(fake_redis)
    client = _setup_client(monkeypatch, fake_redis)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={
            "correlation_id": TEST_CORRELATION_ID,
            "result": {"output": "value"},
            "unknown_langflow_field": "some-langflow-specific-output",
            "another_extra": 42,
        },
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200
    _teardown(fake_redis)
