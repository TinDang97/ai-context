import os

import fakeredis.aioredis
import pytest
from httpx import AsyncClient, ASGITransport
from main import app


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def redis_client():
    """Fake async Redis client — no real Redis needed for unit tests."""
    client = fakeredis.aioredis.FakeRedis()
    yield client
    await client.aclose()


@pytest.fixture
def webhook_secret(monkeypatch):
    """Set CHATWOOT_WEBHOOK_SECRET env var to a known test value."""
    secret = "test_webhook_secret_for_fixtures"
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
    return secret
