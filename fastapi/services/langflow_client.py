"""Langflow HTTP client for extraction and assist flow execution.

Calls Langflow's /api/v1/run/{flow_id} endpoint to run extraction and assist flows.
Three-way EXTRACTION_MODE dispatch:
  - "langflow": LANGFLOW_EXTRACTION_FLOW_ID is set (highest priority)
  - "local":    OLLAMA_EXTRACTION_URL is set and LANGFLOW_EXTRACTION_FLOW_ID is unset
  - "gemini":   neither env var is set (default fallback)
Falls back to direct Gemini when LANGFLOW_ASSIST_FLOW_ID is unset.
"""
import json
import os
import re
from typing import Any

import httpx

from services.gemini_extractor import ExtractionResult, extract_customer_profile

# EXTRACTION_MODE: three-way dispatch — langflow > local > gemini
if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID"):
    EXTRACTION_MODE: str = "langflow"
elif os.environ.get("OLLAMA_EXTRACTION_URL"):
    EXTRACTION_MODE = "local"
else:
    EXTRACTION_MODE = "gemini"

# ASSIST_MODE: "langflow" if assist flow ID is configured, otherwise "gemini"
ASSIST_MODE: str = (
    "langflow" if os.environ.get("LANGFLOW_ASSIST_FLOW_ID") else "gemini"
)


async def run_extraction_flow(conversation_text: str) -> ExtractionResult:
    """Run the extraction flow via Langflow, local Ollama, or direct Gemini.

    Dispatch priority (checked at call time via env vars):
    1. LANGFLOW_EXTRACTION_FLOW_ID set → call Langflow API
    2. OLLAMA_EXTRACTION_URL set → call local Ollama extractor
    3. Neither set → direct Gemini fallback

    Args:
        conversation_text: Full conversation transcript as a single string.

    Returns:
        ExtractionResult with extracted customer profile fields.

    Raises:
        httpx.HTTPStatusError: If Langflow API returns non-200 response.
        httpx.ConnectError: If Ollama is unreachable (propagates for retry).
    """
    flow_id = os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID")

    if flow_id:
        api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
        api_key = os.environ.get("LANGFLOW_API_KEY", "")

        url = f"{api_url}/api/v1/run/{flow_id}"
        headers = {"x-api-key": api_key}
        payload = {"input_value": conversation_text}

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()

        data = response.json()
        output_text: str = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]

        cleaned = _extract_json(output_text)
        parsed = json.loads(cleaned)
        normalized = _normalize_keys(parsed)
        return ExtractionResult.model_validate(normalized)

    ollama_url = os.environ.get("OLLAMA_EXTRACTION_URL")
    if ollama_url:
        from services.local_extractor import extract_with_local_llm  # noqa: PLC0415
        return await extract_with_local_llm(conversation_text, base_url=ollama_url)

    # Default: direct Gemini fallback — no Langflow or local LLM configured
    return await extract_customer_profile(conversation_text)


async def run_assist_flow(
    profile: Any,
    messages: list[dict],
    previous_summary: str | None,
) -> "AssistResponse":  # noqa: F821 — forward ref resolved at runtime
    """Run the assist flow via Langflow or direct Gemini.

    If LANGFLOW_ASSIST_FLOW_ID is set (ASSIST_MODE == "langflow"), posts to Langflow.
    Otherwise falls back to direct Gemini structured output call.

    Args:
        profile: CustomerProfile ORM instance (or compatible namespace with same fields).
        messages: List of message dicts from conversation buffer.
        previous_summary: Previous conversation summary string, or None.

    Returns:
        Validated AssistResponse.
    """
    # Import here to avoid circular import (assist_service -> langflow_client -> assist_schemas)
    from services.assist_schemas import AssistResponse  # noqa: PLC0415

    flow_id = os.environ.get("LANGFLOW_ASSIST_FLOW_ID")

    if flow_id:
        return await _run_via_langflow(flow_id, profile, messages, previous_summary)

    return await _run_via_gemini(profile, messages, previous_summary)


async def _run_via_langflow(
    flow_id: str,
    profile: Any,
    messages: list[dict],
    previous_summary: str | None,
) -> "AssistResponse":
    """Call Langflow Flow for the assist pipeline."""
    from services.assist_schemas import AssistResponse  # noqa: PLC0415

    api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
    api_key = os.environ.get("LANGFLOW_API_KEY", "")

    url = f"{api_url}/api/v1/run/{flow_id}"
    headers = {"x-api-key": api_key}

    payload = {
        "input_value": json.dumps({
            "profile": {
                "name": profile.name if profile else None,
                "sentiment": profile.sentiment if profile else None,
                "conversation_count": profile.conversation_count if profile else 0,
                "key_facts": profile.key_facts if profile else [],
                "channel_history": profile.channel_history if profile else [],
            },
            "messages": messages[-20:],
            "previous_summary": previous_summary,
        })
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()

    data = response.json()
    output_text: str = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]

    # Langflow flows may return markdown-fenced JSON with uppercase keys
    cleaned = _extract_json(output_text)
    parsed = json.loads(cleaned)
    normalized = _normalize_keys(parsed)
    # Langflow may use "summary" instead of "conversation_summary"
    if "summary" in normalized and "conversation_summary" not in normalized:
        normalized["conversation_summary"] = normalized.pop("summary")
    return AssistResponse.model_validate(normalized)


_VALID_VALUES: dict[str, set[str]] = {
    "label": {"positive", "neutral", "negative", "frustrated"},
    "trend": {"escalating", "stable", "improving"},
    "tone": {"empathetic", "professional", "casual"},
    "priority": {"high", "medium", "low"},
}

_FALLBACK: dict[str, str] = {
    "label": "neutral",
    "trend": "stable",
    "tone": "professional",
    "priority": "medium",
}


def _coerce_enum(field: str, value: str) -> str:
    """Coerce an LLM-generated string to the closest valid enum value."""
    valid = _VALID_VALUES.get(field)
    if valid is None:
        return value
    lowered = value.lower().strip()
    # Exact match
    if lowered in valid:
        return lowered
    # Compound values like "negative/frustrated" — take first valid part
    for part in lowered.replace("/", ",").split(","):
        part = part.strip()
        if part in valid:
            return part
    # Partial match — check if any valid value is contained in the string
    for v in valid:
        if v in lowered:
            return v
    return _FALLBACK.get(field, lowered)


def _normalize_keys(obj: Any, _parent_key: str = "") -> Any:
    """Recursively lowercase dict keys and coerce enum-field string values."""
    if isinstance(obj, dict):
        return {
            k.lower(): _normalize_keys(v, _parent_key=k.lower())
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_normalize_keys(item, _parent_key=_parent_key) for item in obj]
    if isinstance(obj, str) and _parent_key in _VALID_VALUES:
        return _coerce_enum(_parent_key, obj)
    return obj


def _extract_json(text: str) -> str:
    """Extract JSON from LLM response, stripping markdown fences and preamble."""
    stripped = text.strip()
    # Strip ```json ... ``` fences
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1]
        stripped = stripped.rsplit("```", 1)[0].strip()
    # If still not starting with {, try to find first { to last }
    if not stripped.startswith("{"):
        match = re.search(r"\{.*\}", stripped, re.DOTALL)
        if match:
            stripped = match.group(0)
    return stripped


async def _run_via_gemini(
    profile: Any,
    messages: list[dict],
    previous_summary: str | None,
) -> "AssistResponse":
    """Call Gemini with structured JSON output for the assist pipeline.

    Uses google-genai Client with response_json_schema for guaranteed
    valid JSON matching AssistResponse schema.
    """
    from google import genai  # noqa: PLC0415
    from services.assist_schemas import AssistResponse  # noqa: PLC0415
    from services.assist_service import _SYSTEM_PROMPT, format_sliding_window  # noqa: PLC0415

    profile_block = _build_profile_context(profile)
    conversation_text = format_sliding_window(messages, previous_summary)

    model = os.getenv("ASSIST_MODEL", "gemini-2.5-flash")

    prompt = (
        f"{_SYSTEM_PROMPT}\n\n"
        f"{profile_block}\n\n"
        f"Analyze this customer conversation and provide assist outputs:\n\n"
        f"{conversation_text}"
    )

    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
    response = await client.aio.models.generate_content(
        model=model,
        contents=prompt,
        config={
            "response_mime_type": "application/json",
            "response_json_schema": AssistResponse.model_json_schema(),
        },
    )

    return AssistResponse.model_validate_json(response.text)


def _build_profile_context(profile: Any) -> str:
    """Format CustomerProfile fields as a structured prompt block."""
    if profile is None:
        return "[Customer Profile]\nNo profile data available — treat as New customer.\n"

    lines = [
        "[Customer Profile]",
        f"Name: {profile.name or 'Unknown'}",
        f"Sentiment history: {profile.sentiment or 'unknown'}",
        f"Conversation count: {profile.conversation_count or 0}",
        f"Issue category: {getattr(profile, 'issue_category', None) or 'unknown'}",
        f"Intent: {getattr(profile, 'intent', None) or 'unknown'}",
    ]

    key_facts = getattr(profile, "key_facts", []) or []
    if key_facts:
        lines.append("Key facts from previous interactions:")
        for fact in key_facts[-5:]:
            lines.append(f"  - {fact}")

    channel_history = getattr(profile, "channel_history", []) or []
    if channel_history:
        lines.append(f"Channel history ({len(channel_history)} conversations):")
        for entry in channel_history[-3:]:
            lines.append(f"  - {entry.get('channel', 'unknown')} conversation {entry.get('conversation_id', '')}")

    return "\n".join(lines) + "\n"
