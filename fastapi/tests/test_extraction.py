"""Tests for Gemini extractor service and Langflow client."""
import importlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock, call, patch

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
    mock_client.aio = MagicMock()
    mock_client.aio.models = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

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
        mock_client.aio = MagicMock()
        mock_client.aio.models = MagicMock()
        mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

        with patch("services.gemini_extractor.genai.Client", return_value=mock_client):
            result = await extract_customer_profile(CONVERSATION_TEXT)

        assert result.sentiment == sentiment


@pytest.mark.asyncio
async def test_extract_customer_profile_key_facts_is_list_of_strings():
    """key_facts field is a list of strings."""
    mock_response = MagicMock()
    mock_response.text = VALID_EXTRACTION_JSON
    mock_client = MagicMock()
    mock_client.aio = MagicMock()
    mock_client.aio.models = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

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
    mock_client.aio = MagicMock()
    mock_client.aio.models = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)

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


# --- CRM dispatch tests ---


def _make_extraction_result() -> ExtractionResult:
    return ExtractionResult(**VALID_EXTRACTION_DICT)


@pytest.mark.asyncio
async def test_extract_conversation_dispatches_crm_task():
    """After successful extraction + upsert, enrich_crm_contact.defer_async is called."""
    extraction = _make_extraction_result()
    contact_meta = {"contact_id": "42", "channel": "chat"}

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.commit = AsyncMock()

    with (
        patch("services.langflow_client.run_extraction_flow", new_callable=AsyncMock, return_value=extraction),
        patch("services.profile_upsert.upsert_customer_profile", new_callable=AsyncMock),
        patch("db.engine.async_session", return_value=mock_session),
        patch("tasks.crm.enrich_crm_contact") as mock_crm,
    ):
        mock_crm.defer_async = AsyncMock()
        from tasks.extraction import _run_extraction
        await _run_extraction(conversation_id="7", messages=[{"content": "hello"}], contact_meta=contact_meta)

    mock_crm.defer_async.assert_called_once_with(
        conversation_id="7",
        contact_id="42",
        channel="chat",
    )


@pytest.mark.asyncio
async def test_extract_conversation_crm_dispatch_failure_does_not_fail_extraction():
    """If enrich_crm_contact.defer_async raises, extraction still completes successfully."""
    extraction = _make_extraction_result()
    contact_meta = {"contact_id": "42", "channel": "chat"}

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.commit = AsyncMock()

    with (
        patch("services.langflow_client.run_extraction_flow", new_callable=AsyncMock, return_value=extraction),
        patch("services.profile_upsert.upsert_customer_profile", new_callable=AsyncMock),
        patch("db.engine.async_session", return_value=mock_session),
        patch("tasks.crm.enrich_crm_contact") as mock_crm,
    ):
        mock_crm.defer_async = AsyncMock(side_effect=Exception("broker unreachable"))

        from tasks.extraction import _run_extraction
        # Should NOT raise — CRM dispatch failure is swallowed
        await _run_extraction(conversation_id="7", messages=[{"content": "hello"}], contact_meta=contact_meta)


@pytest.mark.asyncio
async def test_extract_voice_dispatches_crm_task():
    """Voice extraction also dispatches enrich_crm_contact after successful upsert."""
    extraction = _make_extraction_result()
    contact_meta = {"contact_id": "99", "channel": "voice"}
    audio_bytes = b"fake-audio"

    mock_session = AsyncMock()
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    mock_session.commit = AsyncMock()

    with (
        patch("tasks.extraction.httpx.AsyncClient") as mock_http_cls,
        patch("services.voice_adapter.transcribe_audio", new_callable=AsyncMock, return_value="transcript text"),
        patch("services.langflow_client.run_extraction_flow", new_callable=AsyncMock, return_value=extraction),
        patch("services.profile_upsert.upsert_customer_profile", new_callable=AsyncMock),
        patch("db.engine.async_session", return_value=mock_session),
        patch("tasks.crm.enrich_crm_contact") as mock_crm,
    ):
        mock_crm.defer_async = AsyncMock()
        # Mock httpx download
        mock_response = MagicMock()
        mock_response.content = audio_bytes
        mock_response.raise_for_status = MagicMock()
        mock_http = AsyncMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=False)
        mock_http.get = AsyncMock(return_value=mock_response)
        mock_http_cls.return_value = mock_http

        from tasks.extraction import _run_voice_extraction
        await _run_voice_extraction(conversation_id="11", audio_url="http://example.com/audio.mp3", contact_meta=contact_meta)

    mock_crm.defer_async.assert_called_once_with(
        conversation_id="11",
        contact_id="99",
        channel="voice",
    )


# --- Local extraction dispatch tests ---


@pytest.mark.asyncio
async def test_run_extraction_flow_routes_to_local():
    """run_extraction_flow calls extract_with_local_llm when OLLAMA_EXTRACTION_URL is set and LANGFLOW_EXTRACTION_FLOW_ID is unset."""
    local_result = ExtractionResult(**VALID_EXTRACTION_DICT)

    with (
        patch(
            "services.local_extractor.extract_with_local_llm",
            new_callable=AsyncMock,
            return_value=local_result,
        ) as mock_local,
        patch("services.gemini_extractor.extract_customer_profile", new_callable=AsyncMock) as mock_gemini,
        patch.dict(
            "os.environ",
            {"OLLAMA_EXTRACTION_URL": "http://ollama:11434"},
            clear=False,
        ),
    ):
        # Ensure LANGFLOW_EXTRACTION_FLOW_ID is unset
        import os
        os.environ.pop("LANGFLOW_EXTRACTION_FLOW_ID", None)

        result = await run_extraction_flow(CONVERSATION_TEXT)

    mock_local.assert_called_once_with(CONVERSATION_TEXT, base_url="http://ollama:11434")
    mock_gemini.assert_not_called()
    assert isinstance(result, ExtractionResult)


@pytest.mark.asyncio
async def test_langflow_takes_priority_over_local():
    """LANGFLOW_EXTRACTION_FLOW_ID takes priority over OLLAMA_EXTRACTION_URL (langflow > local > gemini)."""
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
        patch(
            "services.local_extractor.extract_with_local_llm",
            new_callable=AsyncMock,
        ) as mock_local,
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_EXTRACTION_FLOW_ID": "flow-abc",
                "OLLAMA_EXTRACTION_URL": "http://ollama:11434",
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_API_KEY": "test-key",
            },
        ),
    ):
        result = await run_extraction_flow(CONVERSATION_TEXT)

    mock_client.post.assert_called_once()
    mock_local.assert_not_called()
    assert isinstance(result, ExtractionResult)


def test_extraction_mode_resolves_to_local():
    """EXTRACTION_MODE resolves to 'local' when OLLAMA_EXTRACTION_URL is set and LANGFLOW_EXTRACTION_FLOW_ID is unset."""
    import os
    import services.langflow_client as lfc

    # Ensure LANGFLOW_EXTRACTION_FLOW_ID is unset before reloading
    env_backup = {
        k: os.environ.pop(k, None)
        for k in ("LANGFLOW_EXTRACTION_FLOW_ID", "OLLAMA_EXTRACTION_URL")
    }
    try:
        os.environ["OLLAMA_EXTRACTION_URL"] = "http://ollama:11434"
        importlib.reload(lfc)
        assert lfc.EXTRACTION_MODE == "local"
    finally:
        # Restore env
        for k, v in env_backup.items():
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)
        importlib.reload(lfc)
