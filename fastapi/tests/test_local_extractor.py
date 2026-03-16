"""Unit tests for the local Ollama extraction service.

Covers requirements:
- EXTR-LOCAL-01: valid extraction from Ollama response
- EXTR-LOCAL-02: invalid sentiment enum triggers Gemini fallback
- EXTR-LOCAL-05: key_facts capped at 5
- EXTR-LOCAL-06: Ollama connection error propagates (not swallowed)
"""
import json
import logging
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


# --- Shared fixtures ---

VALID_EXTRACTION_DICT = {
    "name": "Jane Doe",
    "intent": "get a refund for a duplicate charge",
    "issue_category": "billing",
    "sentiment": "frustrated",
    "key_facts": [
        "Customer was charged twice in March.",
        "Customer has contacted support three times.",
        "Customer wants a full refund.",
        "Account number is 98765.",
        "Customer is a premium subscriber.",
    ],
}

CONVERSATION_TEXT = "Agent: Hello\nCustomer: I was charged twice this month."


def _make_ollama_response(payload: dict) -> MagicMock:
    """Build a mock Ollama chat response with message.content set to JSON."""
    msg = SimpleNamespace(content=json.dumps(payload))
    return SimpleNamespace(message=msg)


# --- EXTR-LOCAL-01: valid extraction ---


@pytest.mark.asyncio
async def test_extract_with_local_llm_returns_valid_model():
    """extract_with_local_llm() returns a populated ExtractionResult when Ollama
    returns valid JSON matching the schema."""
    from services.gemini_extractor import ExtractionResult
    from services.local_extractor import extract_with_local_llm

    mock_chat = AsyncMock(return_value=_make_ollama_response(VALID_EXTRACTION_DICT))

    with patch("services.local_extractor.AsyncClient") as mock_cls:
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        result = await extract_with_local_llm(CONVERSATION_TEXT)

    assert isinstance(result, ExtractionResult)
    assert result.name == "Jane Doe"
    assert result.intent == "get a refund for a duplicate charge"
    assert result.issue_category == "billing"
    assert result.sentiment == "frustrated"
    assert len(result.key_facts) == 5


# --- EXTR-LOCAL-02: invalid sentiment triggers Gemini fallback ---


@pytest.mark.asyncio
async def test_invalid_sentiment_raises_validation_error(caplog):
    """Invalid sentiment enum value in Ollama response triggers Gemini fallback
    and logs a WARNING."""
    from services.gemini_extractor import ExtractionResult
    from services.local_extractor import extract_with_local_llm

    bad_payload = {**VALID_EXTRACTION_DICT, "sentiment": "angry"}
    mock_chat = AsyncMock(return_value=_make_ollama_response(bad_payload))

    expected_fallback = ExtractionResult(**VALID_EXTRACTION_DICT)
    mock_gemini = AsyncMock(return_value=expected_fallback)

    with (
        patch("services.local_extractor.AsyncClient") as mock_cls,
        patch("services.local_extractor.extract_customer_profile", mock_gemini),
        caplog.at_level(logging.WARNING, logger="services.local_extractor"),
    ):
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        result = await extract_with_local_llm(CONVERSATION_TEXT)

    mock_gemini.assert_awaited_once_with(CONVERSATION_TEXT)
    assert isinstance(result, ExtractionResult)
    assert any("fallback" in record.message.lower() for record in caplog.records)
    assert any(record.levelno == logging.WARNING for record in caplog.records)


# --- EXTR-LOCAL-05: key_facts capped at 5 ---


@pytest.mark.asyncio
async def test_key_facts_capped_at_five():
    """key_facts is truncated to 5 items when the local model returns 6+."""
    from services.local_extractor import extract_with_local_llm

    payload_with_many = {
        **VALID_EXTRACTION_DICT,
        "key_facts": [f"Fact {i}." for i in range(7)],
    }
    mock_chat = AsyncMock(return_value=_make_ollama_response(payload_with_many))

    with patch("services.local_extractor.AsyncClient") as mock_cls:
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        result = await extract_with_local_llm(CONVERSATION_TEXT)

    assert len(result.key_facts) == 5
    assert result.key_facts == ["Fact 0.", "Fact 1.", "Fact 2.", "Fact 3.", "Fact 4."]


# --- EXTR-LOCAL-06: Ollama unavailable propagates exception ---


@pytest.mark.asyncio
async def test_ollama_unavailable_raises():
    """httpx.ConnectError propagates out of extract_with_local_llm — not swallowed."""
    from services.local_extractor import extract_with_local_llm

    mock_chat = AsyncMock(
        side_effect=httpx.ConnectError("Connection refused")
    )

    with patch("services.local_extractor.AsyncClient") as mock_cls:
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        with pytest.raises(httpx.ConnectError):
            await extract_with_local_llm(CONVERSATION_TEXT)


# --- Gemini fallback on JSON decode error ---


@pytest.mark.asyncio
async def test_gemini_fallback_on_validation_error(caplog):
    """Malformed JSON from Ollama triggers Gemini fallback and WARNING log."""
    from services.gemini_extractor import ExtractionResult
    from services.local_extractor import extract_with_local_llm

    # Return malformed JSON (missing closing brace)
    msg = SimpleNamespace(content='{"name": "Bob", "intent": "test"')
    bad_response = SimpleNamespace(message=msg)
    mock_chat = AsyncMock(return_value=bad_response)

    expected_fallback = ExtractionResult(**VALID_EXTRACTION_DICT)
    mock_gemini = AsyncMock(return_value=expected_fallback)

    with (
        patch("services.local_extractor.AsyncClient") as mock_cls,
        patch("services.local_extractor.extract_customer_profile", mock_gemini),
        caplog.at_level(logging.WARNING, logger="services.local_extractor"),
    ):
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        result = await extract_with_local_llm(CONVERSATION_TEXT)

    mock_gemini.assert_awaited_once_with(CONVERSATION_TEXT)
    assert isinstance(result, ExtractionResult)
    assert any("fallback" in record.message.lower() for record in caplog.records)


# --- Model configurable via OLLAMA_EXTRACTION_MODEL env var ---


@pytest.mark.asyncio
async def test_model_configurable_via_env(monkeypatch):
    """The model name passed to client.chat is read from OLLAMA_EXTRACTION_MODEL env var."""
    from services.local_extractor import extract_with_local_llm

    monkeypatch.setenv("OLLAMA_EXTRACTION_MODEL", "custom-model:latest")

    mock_chat = AsyncMock(return_value=_make_ollama_response(VALID_EXTRACTION_DICT))

    with patch("services.local_extractor.AsyncClient") as mock_cls:
        mock_client = MagicMock()
        mock_client.chat = mock_chat
        mock_cls.return_value = mock_client

        await extract_with_local_llm(CONVERSATION_TEXT)

    call_kwargs = mock_chat.call_args
    assert call_kwargs.kwargs["model"] == "custom-model:latest"
