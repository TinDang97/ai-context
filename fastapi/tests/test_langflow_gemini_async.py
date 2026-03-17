"""Tests verifying that Gemini calls in the assist pipeline use the async API.

These tests ensure _run_via_gemini (langflow_client) and extract_customer_profile
(gemini_extractor) await client.aio.models.generate_content — not the sync
client.models.generate_content — so they do not block the event loop.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


VALID_ASSIST_JSON = json.dumps({
    "sentiment": {"label": "positive", "intensity": 0.8, "trend": "improving"},
    "suggested_responses": [
        {"text": "How can I help?", "tone": "empathetic", "confidence": 0.9},
        {"text": "I understand.", "tone": "professional", "confidence": 0.8},
        {"text": "Let me check that.", "tone": "professional", "confidence": 0.7},
    ],
    "next_best_actions": [
        {"action": "Escalate", "reason": "Repeated contact", "priority": "high"}
    ],
    "conversation_summary": ["Customer inquired about billing.", "Agent resolved issue.", "Issue was escalated."],
})

VALID_EXTRACTION_JSON = json.dumps({
    "name": "Jane Doe",
    "intent": "billing inquiry",
    "issue_category": "billing",
    "sentiment": "frustrated",
    "key_facts": ["Customer was charged twice.", "Customer wants refund."],
})

CONVERSATION_TEXT = "Agent: Hello!\nCustomer: I was charged twice."


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_async_gemini_client(response_text: str) -> MagicMock:
    """Build a mock genai.Client whose .aio.models.generate_content is an AsyncMock."""
    mock_response = MagicMock()
    mock_response.text = response_text

    mock_client = MagicMock()
    mock_client.aio = MagicMock()
    mock_client.aio.models = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

    return mock_client


# ---------------------------------------------------------------------------
# _run_via_gemini async API test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_via_gemini_uses_async_api():
    """_run_via_gemini must await client.aio.models.generate_content (not sync)."""
    from services.langflow_client import _run_via_gemini

    mock_client = _make_async_gemini_client(VALID_ASSIST_JSON)

    # Mock profile and module dependencies
    mock_profile = MagicMock()
    mock_profile.name = "Jane"
    mock_profile.sentiment = "positive"
    mock_profile.conversation_count = 1
    mock_profile.key_facts = []
    mock_profile.channel_history = []

    messages = [{"role": "agent", "content": "Hello!"}, {"role": "customer", "content": "Need help."}]

    with (
        patch("google.genai.Client", return_value=mock_client),
        patch("services.assist_service._SYSTEM_PROMPT", "You are an assistant."),
        patch("services.assist_service.format_sliding_window", return_value="conversation text"),
    ):
        from services.assist_schemas import AssistResponse
        result = await _run_via_gemini(mock_profile, messages, None)

    # Assert async method was awaited
    mock_client.aio.models.generate_content.assert_awaited_once()
    # Sync method must NOT have been called
    assert not mock_client.models.generate_content.called
    # Return type must be AssistResponse
    assert isinstance(result, AssistResponse)


@pytest.mark.asyncio
async def test_run_via_gemini_returns_valid_assist_response():
    """_run_via_gemini returns AssistResponse populated from Gemini output."""
    from services.langflow_client import _run_via_gemini
    from services.assist_schemas import AssistResponse

    mock_client = _make_async_gemini_client(VALID_ASSIST_JSON)

    mock_profile = MagicMock()
    mock_profile.name = "Jane"
    mock_profile.sentiment = "positive"
    mock_profile.conversation_count = 1
    mock_profile.key_facts = []
    mock_profile.channel_history = []

    with (
        patch("google.genai.Client", return_value=mock_client),
        patch("services.assist_service._SYSTEM_PROMPT", "You are an assistant."),
        patch("services.assist_service.format_sliding_window", return_value="text"),
    ):
        result = await _run_via_gemini(mock_profile, [], None)

    assert isinstance(result, AssistResponse)
    assert result.sentiment.label == "positive"
    assert len(result.suggested_responses) == 3


# ---------------------------------------------------------------------------
# extract_customer_profile async API test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_extract_customer_profile_uses_async_api():
    """extract_customer_profile must await client.aio.models.generate_content (not sync)."""
    from services.gemini_extractor import extract_customer_profile, ExtractionResult

    mock_client = _make_async_gemini_client(VALID_EXTRACTION_JSON)

    with patch("google.genai.Client", return_value=mock_client):
        result = await extract_customer_profile(CONVERSATION_TEXT)

    # Assert async method was awaited
    mock_client.aio.models.generate_content.assert_awaited_once()
    # Sync method must NOT have been called
    assert not mock_client.models.generate_content.called
    # Return type must be ExtractionResult
    assert isinstance(result, ExtractionResult)


@pytest.mark.asyncio
async def test_extract_customer_profile_async_returns_correct_fields():
    """extract_customer_profile returns correct ExtractionResult from async Gemini response."""
    from services.gemini_extractor import extract_customer_profile, ExtractionResult

    mock_client = _make_async_gemini_client(VALID_EXTRACTION_JSON)

    with patch("google.genai.Client", return_value=mock_client):
        result = await extract_customer_profile(CONVERSATION_TEXT)

    assert isinstance(result, ExtractionResult)
    assert result.name == "Jane Doe"
    assert result.sentiment == "frustrated"
    assert result.issue_category == "billing"
    assert len(result.key_facts) == 2
