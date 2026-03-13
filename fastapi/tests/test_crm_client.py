"""Unit tests for the Twenty CRM REST API client (crm_client.py).

Tests verify:
- find_twenty_person_by_email: found, not found, None/empty email (no HTTP call)
- patch_twenty_person: correct JSON payload with name split, conversation URL with/without base URL
- _infer_tier: new (<3), regular (3-9), enterprise (>=10)
"""
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


# ---------------------------------------------------------------------------
# find_twenty_person_by_email
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_find_person_by_email_found():
    """find_twenty_person_by_email returns UUID string when person exists."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "data": {
            "people": {
                "edges": [
                    {"node": {"id": "abc-123-uuid"}}
                ]
            }
        }
    }

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("services.crm_client.httpx.AsyncClient", return_value=mock_client):
        from services.crm_client import find_twenty_person_by_email
        result = await find_twenty_person_by_email("test@example.com")

    assert result == "abc-123-uuid"


@pytest.mark.asyncio
async def test_find_person_by_email_not_found():
    """find_twenty_person_by_email returns None when no edges returned."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {
        "data": {"people": {"edges": []}}
    }

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.get = AsyncMock(return_value=mock_response)

    with patch("services.crm_client.httpx.AsyncClient", return_value=mock_client):
        from services.crm_client import find_twenty_person_by_email
        result = await find_twenty_person_by_email("nobody@example.com")

    assert result is None


@pytest.mark.asyncio
async def test_find_person_by_email_none_email():
    """find_twenty_person_by_email returns None immediately when email is None (no HTTP call)."""
    mock_client = AsyncMock()

    with patch("services.crm_client.httpx.AsyncClient", return_value=mock_client):
        from services.crm_client import find_twenty_person_by_email
        result = await find_twenty_person_by_email(None)

    assert result is None
    mock_client.__aenter__.assert_not_called()


@pytest.mark.asyncio
async def test_find_person_by_email_empty_string():
    """find_twenty_person_by_email returns None immediately when email is empty string."""
    mock_client = AsyncMock()

    with patch("services.crm_client.httpx.AsyncClient", return_value=mock_client):
        from services.crm_client import find_twenty_person_by_email
        result = await find_twenty_person_by_email("")

    assert result is None
    mock_client.__aenter__.assert_not_called()


# ---------------------------------------------------------------------------
# patch_twenty_person
# ---------------------------------------------------------------------------


def _make_profile(
    name="Alice Smith",
    sentiment="frustrated",
    issue_category="billing",
    conversation_count=5,
):
    """Create a minimal mock CustomerProfile for test use."""
    profile = MagicMock()
    profile.name = name
    profile.sentiment = sentiment
    profile.issue_category = issue_category
    profile.conversation_count = conversation_count
    return profile


@pytest.mark.asyncio
async def test_patch_twenty_person():
    """patch_twenty_person sends correct JSON payload fields."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.patch = AsyncMock(return_value=mock_response)

    profile = _make_profile()

    with (
        patch("services.crm_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict("os.environ", {"CHATWOOT_BASE_URL": ""}, clear=False),
    ):
        from services.crm_client import patch_twenty_person
        await patch_twenty_person(
            person_id="uuid-001",
            profile=profile,
            conversation_id=42,
            channel="web",
        )

    mock_client.patch.assert_called_once()
    call_kwargs = mock_client.patch.call_args[1]
    payload = call_kwargs["json"]

    assert "name" in payload
    assert payload["name"]["firstName"] == "Alice"
    assert payload["name"]["lastName"] == "Smith"
    assert "chatwootConversationUrl" in payload
    assert "inferredTier" in payload
    assert "lastSentiment" in payload
    assert payload["lastSentiment"] == "frustrated"
    assert "lastIssueCategory" in payload
    assert payload["lastIssueCategory"] == "billing"


@pytest.mark.asyncio
async def test_patch_includes_conversation_url():
    """CHATWOOT_BASE_URL set => chatwootConversationUrl == base/conversations/id."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.patch = AsyncMock(return_value=mock_response)

    profile = _make_profile()

    with (
        patch("services.crm_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict("os.environ", {"CHATWOOT_BASE_URL": "http://chatwoot.local"}, clear=False),
    ):
        from services.crm_client import patch_twenty_person
        await patch_twenty_person(
            person_id="uuid-002",
            profile=profile,
            conversation_id=99,
            channel="email",
        )

    payload = mock_client.patch.call_args[1]["json"]
    assert payload["chatwootConversationUrl"] == "http://chatwoot.local/conversations/99"


@pytest.mark.asyncio
async def test_conversation_url_format_no_base():
    """CHATWOOT_BASE_URL unset => chatwootConversationUrl == str(conversation_id)."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.patch = AsyncMock(return_value=mock_response)

    profile = _make_profile()

    # Remove CHATWOOT_BASE_URL entirely
    import os
    env_without_base = {k: v for k, v in os.environ.items() if k != "CHATWOOT_BASE_URL"}

    with (
        patch("services.crm_client.httpx.AsyncClient", return_value=mock_client),
        patch.dict("os.environ", env_without_base, clear=True),
    ):
        from services.crm_client import patch_twenty_person
        await patch_twenty_person(
            person_id="uuid-003",
            profile=profile,
            conversation_id=77,
            channel="web",
        )

    payload = mock_client.patch.call_args[1]["json"]
    assert payload["chatwootConversationUrl"] == "77"


# ---------------------------------------------------------------------------
# _infer_tier
# ---------------------------------------------------------------------------


def test_infer_tier_new():
    """conversation_count < 3 => tier 'new'."""
    from services.crm_client import _infer_tier
    profile = MagicMock()
    for count in (0, 1, 2):
        profile.conversation_count = count
        assert _infer_tier(profile) == "new", f"Expected 'new' for count={count}"


def test_infer_tier_regular():
    """conversation_count 3-9 => tier 'regular'."""
    from services.crm_client import _infer_tier
    profile = MagicMock()
    for count in (3, 5, 9):
        profile.conversation_count = count
        assert _infer_tier(profile) == "regular", f"Expected 'regular' for count={count}"


def test_infer_tier_enterprise():
    """conversation_count >= 10 => tier 'enterprise'."""
    from services.crm_client import _infer_tier
    profile = MagicMock()
    for count in (10, 15, 100):
        profile.conversation_count = count
        assert _infer_tier(profile) == "enterprise", f"Expected 'enterprise' for count={count}"
