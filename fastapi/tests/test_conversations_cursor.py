"""Tests for cursor-based pagination on GET /api/v1/conversations (API-02).

Tests:
    8. Empty DB returns {items: [], next_cursor: null}
    9. 3 conversations with limit=2 returns 2 items and a non-null next_cursor
    10. Providing next_cursor from test 9 returns the remaining page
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


async def _seed_conversations(db_session, count: int) -> list[str]:
    """Seed count conversations, returning list of conversation_ids in insertion order."""
    from db.models import ConversationBuffer, ConversationMeta
    import asyncio

    conv_ids = []
    for i in range(count):
        conv_id = f"cursor-conv-{i:03d}"
        conv_ids.append(conv_id)
        meta = ConversationMeta(
            conversation_id=conv_id,
            contact_id=f"contact-{i}",
            channel="Channel::Email",
            email=f"user{i}@example.com",
            name=f"User {i}",
        )
        db_session.add(meta)
        db_session.add(ConversationBuffer(
            conversation_id=conv_id,
            message={
                "content": f"Message from user {i}",
                "timestamp": f"2024-01-{i+1:02d}T10:00:00Z",
            },
        ))

    await db_session.commit()
    return conv_ids


@pytest.mark.asyncio
async def test_empty_conversations(db_session):
    """GET /api/v1/conversations with no data returns {items: [], next_cursor: null}."""
    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["next_cursor"] is None


@pytest.mark.asyncio
async def test_pagination_with_limit(db_session):
    """3 conversations with limit=2 returns 2 items and a non-null next_cursor."""
    await _seed_conversations(db_session, 3)

    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations?limit=2", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"] is not None
    assert isinstance(body["next_cursor"], str)
    # Validate each item has expected fields
    for item in body["items"]:
        assert "conversation_id" in item
        assert "contact_name" in item
        assert "channel" in item
        assert "next_cursor" not in item  # cursor is at envelope level only


@pytest.mark.asyncio
async def test_cursor_returns_next_page(db_session):
    """Using next_cursor from first page returns the remaining conversations."""
    await _seed_conversations(db_session, 3)

    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            auth = _make_auth_header()
            # Get first page
            page1 = await ac.get("/api/v1/conversations?limit=2", headers=auth)
            assert page1.status_code == 200
            page1_body = page1.json()
            assert len(page1_body["items"]) == 2
            cursor = page1_body["next_cursor"]
            assert cursor is not None

            # Get second page using cursor
            page2 = await ac.get(f"/api/v1/conversations?limit=2&cursor={cursor}", headers=auth)
    finally:
        app.dependency_overrides.clear()

    assert page2.status_code == 200
    page2_body = page2.json()
    # Should return the remaining 1 conversation
    assert len(page2_body["items"]) == 1
    # No more pages
    assert page2_body["next_cursor"] is None

    # Ensure no duplicate IDs across pages
    page1_ids = {item["conversation_id"] for item in page1_body["items"]}
    page2_ids = {item["conversation_id"] for item in page2_body["items"]}
    assert page1_ids.isdisjoint(page2_ids), "Pages must not return duplicate conversations"
