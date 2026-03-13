"""Twenty CRM REST API client.

Provides:
- find_twenty_person_by_email: look up a Twenty CRM person by email, returns UUID or None
- patch_twenty_person: update a Twenty CRM person with enriched customer profile data
- _infer_tier: derive customer tier from conversation count

Design decisions:
- Module reads TWENTY_API_URL and TWENTY_API_KEY once at import time from env vars
- find_twenty_person_by_email uses json.dumps for the filter param (not f-string) per REST spec
- patch_twenty_person uses chatwootConversationUrl with full URL when CHATWOOT_BASE_URL is set
- _infer_tier is deterministic: new (<3), regular (3-9), enterprise (>=10)
- Bearer token auth; httpx.AsyncClient with 10s timeout
"""
import json
import os
from typing import Optional

import httpx

_TWENTY_API_URL = os.environ.get("TWENTY_API_URL", "http://twenty-server:3000")
_TWENTY_API_KEY = os.environ.get("TWENTY_API_KEY", "")


async def find_twenty_person_by_email(email: Optional[str]) -> Optional[str]:
    """Find a Twenty CRM person by email and return their UUID, or None.

    Returns None immediately if email is falsy (no HTTP call).

    Args:
        email: Email address to search for. May be None or empty string.

    Returns:
        Person UUID string if found, None otherwise.
    """
    if not email:
        return None

    api_key = os.environ.get("TWENTY_API_KEY", _TWENTY_API_KEY)
    api_url = os.environ.get("TWENTY_API_URL", _TWENTY_API_URL)

    headers = {"Authorization": f"Bearer {api_key}"}
    filter_param = json.dumps({"emails": {"primaryEmail": {"eq": email}}})

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"{api_url}/rest/people",
            headers=headers,
            params={"filter": filter_param},
        )
        response.raise_for_status()

    data = response.json()
    edges = data.get("data", {}).get("people", {}).get("edges", [])
    if edges:
        return edges[0]["node"]["id"]
    return None


async def patch_twenty_person(
    person_id: str,
    profile,  # CustomerProfile ORM instance
    conversation_id: int,
    channel: str,
) -> None:
    """PATCH a Twenty CRM person with enriched profile data.

    Updates standard fields (name) and custom fields (chatwootConversationUrl,
    inferredTier, lastSentiment, lastIssueCategory).

    Args:
        person_id: Twenty CRM person UUID.
        profile: CustomerProfile ORM instance with extracted attributes.
        conversation_id: Chatwoot conversation ID.
        channel: Conversation channel (e.g., 'web', 'email').
    """
    api_key = os.environ.get("TWENTY_API_KEY", _TWENTY_API_KEY)
    api_url = os.environ.get("TWENTY_API_URL", _TWENTY_API_URL)
    chatwoot_base = os.environ.get("CHATWOOT_BASE_URL", "")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    if chatwoot_base:
        conversation_url = f"{chatwoot_base}/conversations/{conversation_id}"
    else:
        conversation_url = str(conversation_id)

    # Split name into first/last components
    name_parts = (profile.name or "").split() if profile.name else []
    first_name = name_parts[0] if name_parts else ""
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

    payload = {
        "name": {
            "firstName": first_name,
            "lastName": last_name,
        },
        "chatwootConversationUrl": conversation_url,
        "inferredTier": _infer_tier(profile),
        "lastSentiment": profile.sentiment or "neutral",
        "lastIssueCategory": profile.issue_category or "",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.patch(
            f"{api_url}/rest/people/{person_id}",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()


def _infer_tier(profile) -> str:
    """Derive customer tier from conversation count.

    Args:
        profile: CustomerProfile ORM instance with conversation_count.

    Returns:
        'enterprise' if count >= 10, 'regular' if count >= 3, else 'new'.
    """
    if profile.conversation_count >= 10:
        return "enterprise"
    elif profile.conversation_count >= 3:
        return "regular"
    return "new"
