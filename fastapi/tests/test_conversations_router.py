"""Tests for conversations router: GET /api/v1/conversations using PostgreSQL."""
import time

import jwt
import pytest
from httpx import AsyncClient, ASGITransport

from main import app

# ---------------------------------------------------------------------------
# Auth helpers — Phase 25
# ---------------------------------------------------------------------------

_TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


def _make_auth_header(*, user_role: str = "agent") -> dict:
    """Generate a valid JWT Bearer token header for the given role."""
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


async def _seed_db(db_session, conversations: list[dict]) -> None:
    """Pre-populate db_session with conversation_meta and conversation_buffer rows.

    Each conversation dict may have:
        - id: str — conversation_id
        - name: str — contact name
        - channel: str — channel type
        - contact_id: str — contact ID
        - email: str — email address
        - messages: list[dict] — each has content + timestamp
        - sentiment: str | None — for kv_cache assist:card entry
    """
    from db.models import ConversationBuffer, ConversationMeta, KvCache
    import json
    from datetime import datetime, timezone, timedelta

    for conv in conversations:
        conv_id = conv["id"]

        meta = ConversationMeta(
            conversation_id=conv_id,
            contact_id=conv.get("contact_id", "contact-1"),
            channel=conv.get("channel", "Channel::Email"),
            email=conv.get("email", ""),
            name=conv.get("name", "Unknown"),
        )
        db_session.add(meta)

        for msg_data in conv.get("messages", []):
            import json as _json
            buf = ConversationBuffer(
                conversation_id=conv_id,
                message={
                    "content": msg_data.get("content", ""),
                    "timestamp": msg_data.get("timestamp", ""),
                    "contact_id": conv.get("contact_id", "contact-1"),
                    "channel": conv.get("channel", "Channel::Email"),
                },
            )
            db_session.add(buf)

        if conv.get("sentiment"):
            card_value = json.dumps({"sentiment": {"label": conv["sentiment"]}})
            db_session.add(KvCache(
                key=f"assist:card:{conv_id}",
                value=card_value,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ))

    await db_session.commit()


# ---------------------------------------------------------------------------
# Tests: empty DB
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_db_returns_200_with_empty_list(db_session):
    """GET /api/v1/conversations with no conversations returns 200 with empty list."""
    from routers import conversations
    from db.engine import async_session as real_session_factory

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


# ---------------------------------------------------------------------------
# Tests: two conversations with buffer data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_two_conversations_returns_list_with_correct_fields(db_session):
    """Two conversations returns 200 with 2 items with correct fields."""
    await _seed_db(db_session, [
        {
            "id": "conv-100",
            "name": "Alice Smith",
            "channel": "Channel::Email",
            "contact_id": "contact-1",
            "messages": [
                {"content": "Hello I need help", "timestamp": "2024-01-01T10:00:00Z"},
            ],
        },
        {
            "id": "conv-200",
            "name": "Bob Jones",
            "channel": "Channel::Api",
            "contact_id": "contact-2",
            "messages": [
                {"content": "My order is late", "timestamp": "2024-01-01T11:00:00Z"},
            ],
        },
    ])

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
    data = body["items"]
    assert len(data) == 2

    for item in data:
        assert "conversation_id" in item
        assert "contact_name" in item
        assert "channel" in item
        assert "sentiment_label" in item
        assert "last_message_preview" in item
        assert "last_activity" in item

    by_id = {item["conversation_id"]: item for item in data}

    assert by_id["conv-100"]["contact_name"] == "Alice Smith"
    assert by_id["conv-100"]["channel"] == "Channel::Email"
    assert by_id["conv-100"]["last_message_preview"] == "Hello I need help"
    assert by_id["conv-100"]["last_activity"] == "2024-01-01T10:00:00Z"

    assert by_id["conv-200"]["contact_name"] == "Bob Jones"
    assert by_id["conv-200"]["channel"] == "Channel::Api"
    assert by_id["conv-200"]["last_message_preview"] == "My order is late"
    assert by_id["conv-200"]["last_activity"] == "2024-01-01T11:00:00Z"


# ---------------------------------------------------------------------------
# Tests: meta without buffer data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_meta_without_buffer_returns_empty_preview(db_session):
    """Conversation with meta but no buffer messages returns empty preview."""
    await _seed_db(db_session, [
        {
            "id": "conv-300",
            "name": "Carol White",
            "channel": "Channel::Email",
            "messages": [],
        },
    ])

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
    data = response.json()["items"]
    assert len(data) == 1
    assert data[0]["last_message_preview"] == ""
    assert data[0]["last_activity"] == ""


# ---------------------------------------------------------------------------
# Tests: message_count included
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_message_count_reflects_buffer_row_count(db_session):
    """list_conversations includes correct message_count from buffer."""
    await _seed_db(db_session, [
        {
            "id": "conv-400",
            "name": "Dave Brown",
            "channel": "Channel::Email",
            "messages": [
                {"content": "First", "timestamp": "2024-01-01T09:00:00Z"},
                {"content": "Second", "timestamp": "2024-01-01T09:01:00Z"},
                {"content": "Third", "timestamp": "2024-01-01T09:02:00Z"},
            ],
        },
    ])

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
    data = response.json()["items"]
    assert len(data) == 1
    assert data[0]["message_count"] == 3


# ---------------------------------------------------------------------------
# Tests: sentiment from kv_cache
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sentiment_label_from_kv_cache(db_session):
    """Response includes sentiment_label from kv_cache when assist:card exists."""
    await _seed_db(db_session, [
        {
            "id": "conv-500",
            "name": "Eve Davis",
            "channel": "Channel::Email",
            "messages": [
                {"content": "I'm furious!", "timestamp": "2024-01-02T09:00:00Z"},
            ],
            "sentiment": "negative",
        },
    ])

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
    data = response.json()["items"]
    assert len(data) == 1
    assert data[0]["sentiment_label"] == "negative"


@pytest.mark.asyncio
async def test_sentiment_label_null_when_no_assist_card(db_session):
    """sentiment_label is null when no assist:card is cached."""
    await _seed_db(db_session, [
        {
            "id": "conv-600",
            "name": "Frank Miller",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Quick question", "timestamp": "2024-01-02T10:00:00Z"},
            ],
        },
    ])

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
    data = response.json()["items"]
    assert len(data) == 1
    assert data[0]["sentiment_label"] is None


# ---------------------------------------------------------------------------
# Tests: sort by last_activity descending
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_results_sorted_by_created_at_descending(db_session):
    """Results are sorted by conversation created_at descending (newest first).

    The cursor-based endpoint sorts by ConversationMeta.created_at DESC, conversation_id DESC.
    This test verifies the secondary sort (conversation_id DESC) applies when created_at ties.
    IDs are chosen so alphabetical DESC order is deterministic: 'conv-zzz' > 'conv-mmm' > 'conv-aaa'.
    """
    await _seed_db(db_session, [
        {
            "id": "conv-aaa",
            "name": "A Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Early message", "timestamp": "2024-01-01T08:00:00Z"},
            ],
        },
        {
            "id": "conv-zzz",
            "name": "Z Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Latest message", "timestamp": "2024-01-03T12:00:00Z"},
            ],
        },
        {
            "id": "conv-mmm",
            "name": "M Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Middle message", "timestamp": "2024-01-02T10:00:00Z"},
            ],
        },
    ])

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
    data = response.json()["items"]
    assert len(data) == 3

    # Secondary sort by conversation_id DESC when created_at ties (SQLite same-batch insert)
    assert data[0]["conversation_id"] == "conv-zzz"
    assert data[1]["conversation_id"] == "conv-mmm"
    assert data[2]["conversation_id"] == "conv-aaa"


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/conversations/{id}/detail endpoint
# ---------------------------------------------------------------------------


async def _seed_detail_db(db_session, conv_id: str, *, with_profile: bool = True, with_kv_cache: bool = True, messages: list | None = None) -> None:
    """Seed DB for conversation detail tests."""
    from db.models import ConversationBuffer, ConversationMeta, CustomerProfile, KvCache
    import json
    from datetime import datetime, timezone, timedelta

    meta = ConversationMeta(
        conversation_id=conv_id,
        contact_id="contact-detail-1",
        channel="Channel::Email",
        email="test@example.com",
        name="Test User",
    )
    db_session.add(meta)

    msgs = messages if messages is not None else [
        {"role": "customer", "content": "Hello", "timestamp": "2024-01-01T10:00:00Z"},
        {"role": "agent", "content": "Hi there", "timestamp": "2024-01-01T10:01:00Z"},
        {"role": "customer", "content": "I need help", "timestamp": "2024-01-01T10:02:00Z"},
    ]
    for msg in msgs:
        db_session.add(ConversationBuffer(
            conversation_id=conv_id,
            message=msg,
        ))

    if with_profile:
        db_session.add(CustomerProfile(
            chatwoot_contact_id="contact-detail-1",
            name="Test User",
            email="test@example.com",
            sentiment="frustrated",
            intent="refund request",
            issue_category="billing",
            key_facts=["fact1", "fact2"],
        ))

    if with_kv_cache:
        card = {
            "sentiment": {"label": "frustrated", "intensity": 0.85, "trend": "escalating"},
            "conversation_summary": ["Customer is frustrated about billing", "Escalating issue"],
            "suggested_responses": [],
            "next_best_actions": [],
        }
        db_session.add(KvCache(
            key=f"assist:card:{conv_id}",
            value=json.dumps(card),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))

    await db_session.commit()


@pytest.mark.asyncio
async def test_conversation_detail_returns_all_fields(db_session):
    """GET /{id}/detail returns conversation_id, contact, channel, started_at, message_count, messages, analysis."""
    await _seed_detail_db(db_session, "conv-detail-1")

    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/conv-detail-1/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()

    assert data["conversation_id"] == "conv-detail-1"
    assert data["contact"]["name"] == "Test User"
    assert data["contact"]["email"] == "test@example.com"
    assert data["channel"] == "Channel::Email"
    assert "started_at" in data
    assert data["message_count"] == 3
    assert len(data["messages"]) == 3

    analysis = data["analysis"]
    assert analysis["final_sentiment"] == "frustrated"
    assert analysis["sentiment_intensity"] == 0.85
    assert analysis["sentiment_trend"] == "escalating"
    assert len(analysis["conversation_summary"]) == 2
    assert analysis["issue_category"] == "billing"
    assert analysis["intent"] == "refund request"


@pytest.mark.asyncio
async def test_conversation_detail_missing_profile(db_session):
    """GET /{id}/detail returns contact with meta name and null sentiment when no customer_profile."""
    await _seed_detail_db(db_session, "conv-detail-2", with_profile=False)

    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/conv-detail-2/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["contact"]["name"] == "Test User"
    assert data["analysis"]["issue_category"] is None
    assert data["analysis"]["intent"] is None


@pytest.mark.asyncio
async def test_conversation_detail_missing_kv_cache(db_session):
    """GET /{id}/detail returns analysis with null sentiment fields when no kv_cache entry."""
    await _seed_detail_db(db_session, "conv-detail-3", with_kv_cache=False)

    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/conv-detail-3/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["analysis"]["final_sentiment"] is None
    assert data["analysis"]["sentiment_intensity"] is None
    assert data["analysis"]["sentiment_trend"] is None
    assert data["analysis"]["conversation_summary"] == []


@pytest.mark.asyncio
async def test_conversation_detail_not_found(db_session):
    """GET /nonexistent/detail returns 404."""
    from routers import conversations

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/nonexistent-conv/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_conversation_detail_no_n_plus_1(db_session):
    """GET /{id}/detail uses exactly 4 queries (not N+1), even with 10 messages."""
    messages = [
        {"role": "customer", "content": f"Message {i}", "timestamp": f"2024-01-01T10:0{i}:00Z"}
        for i in range(10)
    ]
    await _seed_detail_db(db_session, "conv-detail-4", messages=messages)

    from routers import conversations
    from unittest.mock import AsyncMock, MagicMock, patch

    call_count = []
    original_execute = db_session.execute

    async def counting_execute(stmt, *args, **kwargs):
        call_count.append(1)
        return await original_execute(stmt, *args, **kwargs)

    db_session.execute = counting_execute

    async def override_db():
        yield db_session

    app.dependency_overrides[conversations.get_db_session] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations/conv-detail-4/detail", headers=_make_auth_header())
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["message_count"] == 10
    # Must use exactly 4 queries regardless of message count
    assert len(call_count) == 4, f"Expected 4 queries, got {len(call_count)}"


# ---------------------------------------------------------------------------
# Tests: RBAC-04 — unauthenticated requests return 401
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_conversations_without_token_returns_401():
    """GET /api/v1/conversations without JWT returns 401 MISSING_TOKEN.

    RBAC-04: All dashboard endpoints require valid JWT.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/conversations")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_get_conversation_detail_without_token_returns_401():
    """GET /api/v1/conversations/{id}/detail without JWT returns 401 MISSING_TOKEN.

    RBAC-04: All dashboard endpoints require valid JWT.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/conversations/some-conv-id/detail")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"
