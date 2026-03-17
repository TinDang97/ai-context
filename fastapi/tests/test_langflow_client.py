"""Unit tests for langflow_client: _coerce_enum, _normalize_keys, x-api-key header, summary alias.

Tests verify:
- _coerce_enum: exact match, compound values, case-insensitive, partial match, fallback, unknown field
- _normalize_keys: nested dict lowercasing + enum coercion, list recursion, non-dict passthrough
- _run_via_langflow: uses x-api-key header (not Authorization: Bearer)
- _run_via_langflow: aliases "summary" key to "conversation_summary" when absent
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.langflow_client import _coerce_enum, _normalize_keys


# ---------------------------------------------------------------------------
# TestCoerceEnum
# ---------------------------------------------------------------------------


class TestCoerceEnum:
    """Tests for _coerce_enum() enum normalization logic."""

    def test_exact_match_returns_value(self):
        """_coerce_enum returns value unchanged when it is an exact match."""
        assert _coerce_enum("label", "positive") == "positive"

    def test_exact_match_trend(self):
        """_coerce_enum returns exact match for trend field."""
        assert _coerce_enum("trend", "escalating") == "escalating"

    def test_compound_value_returns_first_valid_part(self):
        """_coerce_enum('label', 'negative/frustrated') returns 'negative' (first valid part)."""
        result = _coerce_enum("label", "negative/frustrated")
        assert result in ("negative", "frustrated")

    def test_compound_slash_value_first_valid(self):
        """_coerce_enum picks the first valid component from slash-separated compound value."""
        # "negative/frustrated" — "negative" comes before "frustrated" in the split
        result = _coerce_enum("label", "negative/frustrated")
        assert result == "negative"

    def test_case_insensitive_uppercase(self):
        """_coerce_enum('label', 'NEUTRAL') returns 'neutral' (case insensitive)."""
        assert _coerce_enum("label", "NEUTRAL") == "neutral"

    def test_case_insensitive_mixed(self):
        """_coerce_enum handles mixed-case input."""
        assert _coerce_enum("label", "Positive") == "positive"

    def test_partial_match_returns_contained_value(self):
        """_coerce_enum('tone', 'somewhat empathetic') returns 'empathetic' (partial match)."""
        assert _coerce_enum("tone", "somewhat empathetic") == "empathetic"

    def test_fallback_for_gibberish(self):
        """_coerce_enum('label', 'gibberish') returns 'neutral' (fallback for unknown value)."""
        assert _coerce_enum("label", "gibberish") == "neutral"

    def test_fallback_for_trend_unknown(self):
        """_coerce_enum('trend', 'random') returns 'stable' (trend fallback)."""
        assert _coerce_enum("trend", "random_value_xyz") == "stable"

    def test_unknown_field_passthrough(self):
        """_coerce_enum returns value unchanged for unknown field names."""
        assert _coerce_enum("unknown_field", "whatever") == "whatever"

    def test_unknown_field_any_string(self):
        """_coerce_enum passes through any string for fields not in _VALID_VALUES."""
        assert _coerce_enum("custom_field", "HELLO_WORLD") == "HELLO_WORLD"

    def test_priority_high(self):
        """_coerce_enum('priority', 'high') returns 'high' (exact match)."""
        assert _coerce_enum("priority", "high") == "high"

    def test_priority_fallback(self):
        """_coerce_enum('priority', 'unknown') returns 'medium' (priority fallback)."""
        assert _coerce_enum("priority", "unknown_priority") == "medium"


# ---------------------------------------------------------------------------
# TestNormalizeKeys
# ---------------------------------------------------------------------------


class TestNormalizeKeys:
    """Tests for _normalize_keys() recursive key normalization."""

    def test_nested_dict_lowercases_keys(self):
        """_normalize_keys lowercases all dict keys recursively."""
        result = _normalize_keys({"Sentiment": {"Label": "Positive"}})
        assert "sentiment" in result
        assert "label" in result["sentiment"]

    def test_nested_dict_coerces_enum_values(self):
        """_normalize_keys coerces enum values in nested dicts."""
        result = _normalize_keys({"Sentiment": {"Label": "Positive"}})
        assert result["sentiment"]["label"] == "positive"

    def test_list_recursion(self):
        """_normalize_keys handles list items recursively."""
        result = _normalize_keys({"Items": [{"Priority": "HIGH"}]})
        assert "items" in result
        assert len(result["items"]) == 1
        assert "priority" in result["items"][0]

    def test_list_recursion_enum_coercion(self):
        """_normalize_keys coerces enum values inside list items."""
        result = _normalize_keys({"Items": [{"Priority": "HIGH"}]})
        # "HIGH" lowercased to "high" matches the valid priority value
        assert result["items"][0]["priority"] == "high"

    def test_non_dict_string_passthrough(self):
        """_normalize_keys passes through plain string unchanged."""
        assert _normalize_keys("plain string") == "plain string"

    def test_non_dict_int_passthrough(self):
        """_normalize_keys passes through int unchanged."""
        assert _normalize_keys(42) == 42

    def test_non_dict_none_passthrough(self):
        """_normalize_keys passes through None unchanged."""
        assert _normalize_keys(None) is None

    def test_empty_dict(self):
        """_normalize_keys handles empty dict."""
        assert _normalize_keys({}) == {}

    def test_empty_list(self):
        """_normalize_keys handles empty list."""
        assert _normalize_keys([]) == []

    def test_flat_dict_lowercased(self):
        """_normalize_keys lowercases all keys in a flat dict."""
        result = _normalize_keys({"Name": "Alice", "Score": 0.9})
        assert "name" in result
        assert "score" in result
        assert result["name"] == "Alice"


# ---------------------------------------------------------------------------
# TestRunViaLangflow
# ---------------------------------------------------------------------------


class TestRunViaLangflow:
    """Tests for _run_via_langflow: HTTP client behavior."""

    @pytest.mark.asyncio
    async def test_uses_x_api_key_header_not_bearer(self, monkeypatch):
        """_run_via_langflow must use 'x-api-key' header, not 'Authorization: Bearer'."""
        monkeypatch.setenv("LANGFLOW_API_URL", "http://langflow-test:7860")
        monkeypatch.setenv("LANGFLOW_API_KEY", "test-api-key-xyz")
        monkeypatch.setenv("LANGFLOW_ASSIST_FLOW_ID", "test-flow-id-abc")

        valid_response_data = {
            "outputs": [{
                "outputs": [{
                    "results": {
                        "message": {
                            "text": json.dumps({
                                "sentiment": {
                                    "label": "positive",
                                    "intensity": 0.8,
                                    "trend": "stable",
                                },
                                "suggested_responses": [
                                    {"text": "How can I help?", "tone": "empathetic", "confidence": 0.9},
                                    {"text": "Let me check that.", "tone": "professional", "confidence": 0.8},
                                    {"text": "Sure thing!", "tone": "casual", "confidence": 0.7},
                                ],
                                "next_best_actions": [
                                    {"action": "Verify account", "reason": "Identity needed", "priority": "high"},
                                ],
                                "conversation_summary": [
                                    "Customer asked about billing.",
                                    "Agent offered refund.",
                                    "Resolution pending.",
                                ],
                            })
                        }
                    }
                }]
            }]
        }

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=valid_response_data)

        captured_headers = {}

        async def mock_post(url, *, json=None, headers=None, **kwargs):
            captured_headers.update(headers or {})
            return mock_response

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = mock_post

        with patch("services.langflow_client.httpx.AsyncClient", return_value=mock_client):
            from services.langflow_client import _run_via_langflow
            profile = MagicMock()
            profile.name = "Alice"
            profile.sentiment = "positive"
            profile.conversation_count = 3
            profile.key_facts = []
            profile.channel_history = []

            await _run_via_langflow("test-flow-id-abc", profile, [], None)

        assert "x-api-key" in captured_headers, (
            f"Expected 'x-api-key' header, got headers: {captured_headers}"
        )
        assert captured_headers["x-api-key"] == "test-api-key-xyz"
        assert "Authorization" not in captured_headers, (
            "Must NOT send Authorization: Bearer — Langflow uses x-api-key"
        )

    @pytest.mark.asyncio
    async def test_summary_alias_to_conversation_summary(self, monkeypatch):
        """_run_via_langflow aliases 'summary' -> 'conversation_summary' when absent in response."""
        monkeypatch.setenv("LANGFLOW_API_URL", "http://langflow-test:7860")
        monkeypatch.setenv("LANGFLOW_API_KEY", "test-api-key-xyz")

        # Response uses "summary" instead of "conversation_summary"
        response_with_summary_alias = {
            "outputs": [{
                "outputs": [{
                    "results": {
                        "message": {
                            "text": json.dumps({
                                "sentiment": {
                                    "label": "neutral",
                                    "intensity": 0.3,
                                    "trend": "stable",
                                },
                                "suggested_responses": [
                                    {"text": "I understand.", "tone": "empathetic", "confidence": 0.85},
                                    {"text": "Let me assist.", "tone": "professional", "confidence": 0.80},
                                    {"text": "Of course.", "tone": "casual", "confidence": 0.75},
                                ],
                                "next_best_actions": [
                                    {"action": "Follow up", "reason": "Customer waiting", "priority": "medium"},
                                ],
                                # Using "summary" instead of "conversation_summary"
                                "summary": [
                                    "Customer raised an issue.",
                                    "Issue is under review.",
                                    "Next steps defined.",
                                ],
                            })
                        }
                    }
                }]
            }]
        }

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=response_with_summary_alias)

        async def mock_post(url, *, json=None, headers=None, **kwargs):
            return mock_response

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = mock_post

        with patch("services.langflow_client.httpx.AsyncClient", return_value=mock_client):
            from services.langflow_client import _run_via_langflow
            profile = MagicMock()
            profile.name = "Bob"
            profile.sentiment = "neutral"
            profile.conversation_count = 1
            profile.key_facts = []
            profile.channel_history = []

            result = await _run_via_langflow("flow-id-xyz", profile, [], None)

        # "summary" must be aliased to "conversation_summary"
        assert result.conversation_summary == [
            "Customer raised an issue.",
            "Issue is under review.",
            "Next steps defined.",
        ]
