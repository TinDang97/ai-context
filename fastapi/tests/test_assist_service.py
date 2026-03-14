"""Unit tests for assist service — infer_tier, format_sliding_window, build_context_card, run_assist_pipeline."""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import insert

from services.assist_schemas import (
    AssistResponse,
    NextBestAction,
    SentimentResult,
    SuggestedResponse,
)
from services.assist_service import (
    build_context_card,
    format_sliding_window,
    infer_tier,
    run_assist_pipeline,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_profile(conversation_count: int, sentiment: str | None = None, channel_history: list | None = None):
    """Return a simple namespace object that looks like CustomerProfile."""
    from types import SimpleNamespace
    return SimpleNamespace(
        id=1,
        chatwoot_contact_id=42,
        name="Test User",
        email="test@example.com",
        phone=None,
        sentiment=sentiment,
        intent="billing inquiry",
        issue_category="billing",
        key_facts=["Fact 1", "Fact 2", "Fact 3", "Fact 4", "Fact 5"],
        channel_history=channel_history or [],
        conversation_count=conversation_count,
        first_seen=None,
        last_seen=None,
    )


def _make_assist_response() -> AssistResponse:
    return AssistResponse(
        sentiment=SentimentResult(label="neutral", intensity=0.5, trend="stable"),
        suggested_responses=[
            SuggestedResponse(text="Reply 1", tone="professional", confidence=0.9),
            SuggestedResponse(text="Reply 2", tone="empathetic", confidence=0.8),
            SuggestedResponse(text="Reply 3", tone="casual", confidence=0.7),
        ],
        next_best_actions=[
            NextBestAction(action="Escalate", reason="Long wait time", priority="high"),
        ],
        conversation_summary=["Point 1", "Point 2", "Point 3"],
    )


# ---------------------------------------------------------------------------
# infer_tier tests
# ---------------------------------------------------------------------------

def test_infer_tier_vip():
    """conversation_count >= 10, no frustrated in last 3 channel_history -> VIP."""
    profile = _make_profile(
        conversation_count=12,
        sentiment="positive",
        channel_history=[
            {"channel": "email", "conversation_id": 1, "timestamp": "2024-01-01", "sentiment": "positive"},
            {"channel": "web", "conversation_id": 2, "timestamp": "2024-01-02", "sentiment": "neutral"},
            {"channel": "web", "conversation_id": 3, "timestamp": "2024-01-03", "sentiment": "positive"},
        ],
    )
    assert infer_tier(profile) == "VIP"


def test_infer_tier_returning():
    """conversation_count >= 5 but < 10 -> Returning."""
    profile = _make_profile(conversation_count=7)
    assert infer_tier(profile) == "Returning"


def test_infer_tier_new():
    """conversation_count < 5 -> New."""
    profile = _make_profile(conversation_count=2)
    assert infer_tier(profile) == "New"


def test_infer_tier_frustrated_blocks_vip():
    """conversation_count >= 10 but frustrated in last 3 channel_history -> Returning (not VIP)."""
    profile = _make_profile(
        conversation_count=15,
        channel_history=[
            {"channel": "email", "conversation_id": 10, "timestamp": "2024-01-01", "sentiment": "frustrated"},
            {"channel": "web", "conversation_id": 11, "timestamp": "2024-01-02", "sentiment": "neutral"},
            {"channel": "web", "conversation_id": 12, "timestamp": "2024-01-03", "sentiment": "positive"},
        ],
    )
    assert infer_tier(profile) == "Returning"


def test_infer_tier_vip_no_channel_history_sentiment_uses_profile_sentiment():
    """When channel_history entries lack sentiment, check profile.sentiment field."""
    profile = _make_profile(
        conversation_count=10,
        sentiment="positive",
        channel_history=[
            {"channel": "email", "conversation_id": 1, "timestamp": "2024-01-01"},
            {"channel": "web", "conversation_id": 2, "timestamp": "2024-01-02"},
        ],
    )
    # Profile sentiment is positive, so VIP is valid
    assert infer_tier(profile) == "VIP"


def test_infer_tier_vip_blocked_by_profile_sentiment():
    """When channel_history entries lack sentiment, profile.sentiment == 'frustrated' blocks VIP."""
    profile = _make_profile(
        conversation_count=10,
        sentiment="frustrated",
        channel_history=[
            {"channel": "email", "conversation_id": 1, "timestamp": "2024-01-01"},
        ],
    )
    assert infer_tier(profile) == "Returning"


# ---------------------------------------------------------------------------
# format_sliding_window tests
# ---------------------------------------------------------------------------

def test_format_sliding_window_caps_at_20():
    """Pass 30 messages; only last 20 should appear in the output."""
    messages = [
        {"content": f"Message {i}", "contact_id": 1, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"}
        for i in range(30)
    ]
    result = format_sliding_window(messages, previous_summary=None)
    # Last 20 messages are 10..29
    assert "Message 10" in result
    assert "Message 29" in result
    # First 10 should NOT appear
    assert "Message 0\n" not in result
    assert "Message 9\n" not in result


def test_format_sliding_window_includes_summary():
    """Previous summary is prepended to the formatted text."""
    messages = [
        {"content": "Hello", "contact_id": 1, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"}
    ]
    summary = "Customer called about billing last week."
    result = format_sliding_window(messages, previous_summary=summary)
    assert summary in result
    assert "Hello" in result


def test_format_sliding_window_no_summary():
    """No previous summary — output is just the messages."""
    messages = [
        {"content": "Help me", "contact_id": 1, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"}
    ]
    result = format_sliding_window(messages, previous_summary=None)
    assert "Help me" in result


# ---------------------------------------------------------------------------
# build_context_card tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_build_context_card_fields():
    """Mock DB query; verify all ContextCardResponse fields are populated."""
    profile = _make_profile(
        conversation_count=6,
        channel_history=[{"channel": "email", "conversation_id": 42, "timestamp": "2024-01-01"}],
    )

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = profile
    mock_session.execute.return_value = mock_result

    card = await build_context_card(mock_session, contact_id=42)

    assert card.name == "Test User"
    assert len(card.channel_history) == 1
    assert card.inferred_tier == "Returning"
    # past_issue_summary is last 5 key_facts joined
    assert "Fact 1" in card.past_issue_summary
    assert "Fact 5" in card.past_issue_summary


# ---------------------------------------------------------------------------
# run_assist_pipeline tests (PostgreSQL-backed — no redis_client parameter)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_assist_pipeline_returns_assist_response(db_session):
    """Pipeline reads buffer from ConversationBuffer table, returns AssistResponse."""
    from db.models import ConversationBuffer, CustomerProfile

    # Seed ConversationBuffer with messages
    db_session.add(ConversationBuffer(
        conversation_id="1",
        message={"content": "Hello", "contact_id": 42, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"},
    ))
    # Seed CustomerProfile
    db_session.add(CustomerProfile(
        chatwoot_contact_id="42",
        name="Test User",
        email="test@example.com",
        conversation_count=6,
        key_facts=[],
        channel_history=[],
    ))
    await db_session.commit()

    assist_response = _make_assist_response()

    with patch("services.assist_service.run_assist_flow", new=AsyncMock(return_value=assist_response)):
        result = await run_assist_pipeline(db_session, conversation_id=1, contact_id=42)

    assert isinstance(result, AssistResponse)
    assert result.sentiment.label == "neutral"
    assert len(result.suggested_responses) == 3
    assert len(result.next_best_actions) == 1
    assert len(result.conversation_summary) == 3


@pytest.mark.asyncio
async def test_run_assist_pipeline_stores_summary(db_session):
    """After pipeline runs, summary should be stored in kv_cache at assist:summary:{id}."""
    from db.models import ConversationBuffer, CustomerProfile, KvCache
    from sqlalchemy import select

    db_session.add(ConversationBuffer(
        conversation_id="99",
        message={"content": "Test", "contact_id": 10, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"},
    ))
    db_session.add(CustomerProfile(
        chatwoot_contact_id="10",
        name="Test",
        conversation_count=1,
        key_facts=[],
        channel_history=[],
    ))
    await db_session.commit()

    assist_response = _make_assist_response()

    with patch("services.assist_service.run_assist_flow", new=AsyncMock(return_value=assist_response)):
        await run_assist_pipeline(db_session, conversation_id=99, contact_id=10)

    # Verify summary stored in kv_cache
    result = await db_session.execute(
        select(KvCache.value).where(KvCache.key == "assist:summary:99")
    )
    stored = result.scalar_one_or_none()
    assert stored is not None
    assert len(stored) > 0


@pytest.mark.asyncio
async def test_run_assist_pipeline_reads_previous_summary(db_session):
    """Pipeline reads previous summary from kv_cache and passes it to run_assist_flow."""
    from db.models import ConversationBuffer, CustomerProfile, KvCache

    db_session.add(ConversationBuffer(
        conversation_id="500",
        message={"content": "Hello again", "contact_id": 55, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"},
    ))
    db_session.add(CustomerProfile(
        chatwoot_contact_id="55",
        name="Returning User",
        conversation_count=3,
        key_facts=[],
        channel_history=[],
    ))
    # Seed existing summary in kv_cache
    db_session.add(KvCache(
        key="assist:summary:500",
        value="- Customer had billing issue last time",
        expires_at=None,
    ))
    await db_session.commit()

    assist_response = _make_assist_response()
    captured_kwargs = {}

    async def mock_flow(profile, messages, previous_summary=None):
        captured_kwargs["previous_summary"] = previous_summary
        return assist_response

    with patch("services.assist_service.run_assist_flow", new=mock_flow):
        await run_assist_pipeline(db_session, conversation_id=500, contact_id=55)

    # Verify the previous summary was passed
    assert captured_kwargs.get("previous_summary") is not None
    assert "billing" in captured_kwargs["previous_summary"]


@pytest.mark.asyncio
async def test_run_assist_pipeline_no_redis_client_param(db_session):
    """run_assist_pipeline does NOT accept redis_client as a parameter."""
    import inspect
    sig = inspect.signature(run_assist_pipeline)
    assert "redis_client" not in sig.parameters, (
        "run_assist_pipeline should not have redis_client param after migration"
    )


# ---------------------------------------------------------------------------
# Langfuse instrumentation tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_langfuse_noop_without_env(db_session, monkeypatch):
    """When LANGFUSE_SECRET_KEY is unset, the pipeline runs without error.

    Langfuse no-ops gracefully when credentials are missing — this test
    confirms the instrumentation does not break the pipeline code path.
    """
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)

    from db.models import ConversationBuffer, CustomerProfile
    db_session.add(ConversationBuffer(
        conversation_id="200",
        message={"content": "Test noop", "contact_id": 20, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"},
    ))
    db_session.add(CustomerProfile(
        chatwoot_contact_id="20",
        name="Noop User",
        conversation_count=3,
        key_facts=[],
        channel_history=[],
    ))
    await db_session.commit()

    assist_response = _make_assist_response()

    with patch("services.assist_service.run_assist_flow", new=AsyncMock(return_value=assist_response)):
        # Must not raise even without Langfuse credentials
        result = await run_assist_pipeline(db_session, conversation_id=200, contact_id=20)

    assert isinstance(result, AssistResponse)


@pytest.mark.asyncio
async def test_run_assist_pipeline_accepts_trace_id(db_session):
    """run_assist_pipeline accepts an optional trace_id without error."""
    from db.models import ConversationBuffer, CustomerProfile
    db_session.add(ConversationBuffer(
        conversation_id="201",
        message={"content": "Trace test", "contact_id": 21, "channel": "web", "timestamp": "2024-01-01T00:00:00Z"},
    ))
    db_session.add(CustomerProfile(
        chatwoot_contact_id="21",
        name="Trace User",
        conversation_count=3,
        key_facts=[],
        channel_history=[],
    ))
    await db_session.commit()

    assist_response = _make_assist_response()

    with patch("services.assist_service.run_assist_flow", new=AsyncMock(return_value=assist_response)):
        # trace_id must be 32 lowercase hex chars for Langfuse; arbitrary strings are
        # silently dropped (see assist_service validation guard)
        result = await run_assist_pipeline(
            db_session, conversation_id=201, contact_id=21,
            trace_id="0" * 32
        )

    assert isinstance(result, AssistResponse)
