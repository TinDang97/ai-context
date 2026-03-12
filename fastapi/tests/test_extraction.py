"""Tests for Gemini extractor service and Langflow client."""
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from services.gemini_extractor import ExtractionResult, extract_customer_profile
from services.langflow_client import run_extraction_flow


# --- Fixtures ---

VALID_EXTRACTION_JSON = """{
    "name": "Jane Doe",
    "intent": "billing inquiry",
    "issue_category": "billing",
    "sentiment": "frustrated",
    "key_facts": [
        "Customer received incorrect invoice.",
        "Customer has been charged twice.",
        "Customer wants a refund.",
        "Customer called support three times.",
        "Account number is 12345."
    ]
}"""

VALID_EXTRACTION_DICT: dict[str, Any] = {
    "name": "Jane Doe",
    "intent": "billing inquiry",
    "issue_category": "billing",
    "sentiment": "frustrated",
    "key_facts": [
        "Customer received incorrect invoice.",
        "Customer has been charged twice.",
        "Customer wants a refund.",
        "Customer called support three times.",
        "Account number is 12345.",
    ],
}

CONVERSATION_TEXT = "Agent: Hello, how can I help?\nCustomer: I was charged twice this month."


# --- Gemini extractor tests ---


@pytest.mark.asyncio
async def test_extract_customer_profile_returns_valid_model():
    """extract_customer_profile returns a populated ExtractionResult Pydantic model."""
    mock_response = MagicMock()
    mock_response.text = VALID_EXTRACTION_JSON

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.gemini_extractor.genai.Client", return_value=mock_client):
        result = await extract_customer_profile(CONVERSATION_TEXT)

    assert isinstance(result, ExtractionResult)
    assert result.name == "Jane Doe"
    assert result.intent == "billing inquiry"
    assert result.issue_category == "billing"
    assert result.key_facts == VALID_EXTRACTION_DICT["key_facts"]


@pytest.mark.asyncio
async def test_extract_customer_profile_sentiment_enum():
    """Extraction returns correct sentinel values for sentiment field."""
    for sentiment in ("positive", "neutral", "negative", "frustrated"):
        payload = {**VALID_EXTRACTION_DICT, "sentiment": sentiment}
        import json

        mock_response = MagicMock()
        mock_response.text = json.dumps(payload)
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = mock_response

        with patch("services.gemini_extractor.genai.Client", return_value=mock_client):
            result = await extract_customer_profile(CONVERSATION_TEXT)

        assert result.sentiment == sentiment


@pytest.mark.asyncio
async def test_extract_customer_profile_key_facts_is_list_of_strings():
    """key_facts field is a list of strings."""
    mock_response = MagicMock()
    mock_response.text = VALID_EXTRACTION_JSON
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.gemini_extractor.genai.Client", return_value=mock_client):
        result = await extract_customer_profile(CONVERSATION_TEXT)

    assert isinstance(result.key_facts, list)
    assert all(isinstance(f, str) for f in result.key_facts)


@pytest.mark.asyncio
async def test_extract_customer_profile_empty_text():
    """Extraction handles empty conversation text without crashing."""
    payload = {**VALID_EXTRACTION_DICT, "name": "", "intent": "", "key_facts": []}
    import json

    mock_response = MagicMock()
    mock_response.text = json.dumps(payload)
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.gemini_extractor.genai.Client", return_value=mock_client):
        result = await extract_customer_profile("")

    assert isinstance(result, ExtractionResult)


# --- Langflow client tests ---


@pytest.mark.asyncio
async def test_run_extraction_flow_calls_correct_api_path():
    """run_extraction_flow POSTs to /api/v1/run/{flow_id} with correct input_value."""
    flow_id = "test-flow-123"
    api_url = "http://langflow:7860"

    nested_response = {
        "outputs": [
            {
                "outputs": [
                    {"results": {"message": {"text": VALID_EXTRACTION_JSON}}}
                ]
            }
        ]
    }

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = nested_response
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with (
        patch("services.langflow_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_API_URL": api_url,
                "LANGFLOW_EXTRACTION_FLOW_ID": flow_id,
                "LANGFLOW_API_KEY": "test-key",
            },
        ),
    ):
        result = await run_extraction_flow(CONVERSATION_TEXT)

    mock_client.post.assert_called_once()
    call_args = mock_client.post.call_args
    assert f"/api/v1/run/{flow_id}" in call_args[0][0]
    assert call_args[1]["json"]["input_value"] == CONVERSATION_TEXT
    assert isinstance(result, ExtractionResult)


@pytest.mark.asyncio
async def test_run_extraction_flow_parses_nested_response():
    """run_extraction_flow correctly parses outputs[0].outputs[0].results.message.text."""
    nested_response = {
        "outputs": [
            {
                "outputs": [
                    {"results": {"message": {"text": VALID_EXTRACTION_JSON}}}
                ]
            }
        ]
    }

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = nested_response
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with (
        patch("services.langflow_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_EXTRACTION_FLOW_ID": "flow-abc",
                "LANGFLOW_API_KEY": "key",
            },
        ),
    ):
        result = await run_extraction_flow(CONVERSATION_TEXT)

    assert result.name == "Jane Doe"
    assert result.sentiment == "frustrated"


@pytest.mark.asyncio
async def test_run_extraction_flow_raises_on_non_200():
    """run_extraction_flow raises httpx.HTTPStatusError on non-200 response."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 500
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Server error", request=MagicMock(), response=mock_response
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with (
        patch("services.langflow_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_EXTRACTION_FLOW_ID": "flow-abc",
                "LANGFLOW_API_KEY": "key",
            },
        ),
    ):
        with pytest.raises(httpx.HTTPStatusError):
            await run_extraction_flow(CONVERSATION_TEXT)
