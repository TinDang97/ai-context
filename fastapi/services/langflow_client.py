"""Langflow HTTP client for extraction and assist flow execution.

Calls Langflow's /api/v1/run/{flow_id} endpoint to run extraction and assist flows.
Three-way EXTRACTION_MODE dispatch:
  - "langflow": LANGFLOW_EXTRACTION_FLOW_ID is set (highest priority)
  - "local":    OLLAMA_EXTRACTION_URL is set and LANGFLOW_EXTRACTION_FLOW_ID is unset
  - "gemini":   neither env var is set (default fallback)
Falls back to direct Anthropic Claude when LANGFLOW_ASSIST_FLOW_ID is unset.
"""
import json
import os
from typing import Any

import anthropic
import httpx

from services.gemini_extractor import ExtractionResult, extract_customer_profile

# EXTRACTION_MODE: three-way dispatch — langflow > local > gemini
if os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID"):
    EXTRACTION_MODE: str = "langflow"
elif os.environ.get("OLLAMA_EXTRACTION_URL"):
    EXTRACTION_MODE = "local"
else:
    EXTRACTION_MODE = "gemini"

# ASSIST_MODE: "langflow" if assist flow ID is configured, otherwise "anthropic"
ASSIST_MODE: str = (
    "langflow" if os.environ.get("LANGFLOW_ASSIST_FLOW_ID") else "anthropic"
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
        headers = {"Authorization": f"Bearer {api_key}"}
        payload = {"input_value": conversation_text}

        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()

        data = response.json()
        output_text: str = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]

        return ExtractionResult.model_validate_json(output_text)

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
    """Run the assist flow via Langflow or direct Anthropic based on ASSIST_MODE.

    If LANGFLOW_ASSIST_FLOW_ID is set (ASSIST_MODE == "langflow"), posts to Langflow.
    Otherwise falls back to direct Anthropic Claude Sonnet 4.6 structured output call.

    Args:
        profile: CustomerProfile ORM instance (or compatible namespace with same fields).
        messages: List of message dicts from conversation buffer.
        previous_summary: Previous conversation summary string, or None.

    Returns:
        Validated AssistResponse from Claude.
    """
    # Import here to avoid circular import (assist_service -> langflow_client -> assist_schemas)
    from services.assist_schemas import AssistResponse  # noqa: PLC0415

    flow_id = os.environ.get("LANGFLOW_ASSIST_FLOW_ID")

    if flow_id:
        return await _run_via_langflow(flow_id, profile, messages, previous_summary)

    return await _run_via_anthropic(profile, messages, previous_summary)


async def _run_via_langflow(
    flow_id: str,
    profile: Any,
    messages: list[dict],
    previous_summary: str | None,
) -> "AssistResponse":
    """Call Langflow Flow C for the assist pipeline."""
    from services.assist_schemas import AssistResponse  # noqa: PLC0415

    api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
    api_key = os.environ.get("LANGFLOW_API_KEY", "")

    url = f"{api_url}/api/v1/run/{flow_id}"
    headers = {"Authorization": f"Bearer {api_key}"}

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

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()

    data = response.json()
    output_text: str = data["outputs"][0]["outputs"][0]["results"]["message"]["text"]

    return AssistResponse.model_validate_json(output_text)


import re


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


async def _run_via_anthropic(
    profile: Any,
    messages: list[dict],
    previous_summary: str | None,
) -> "AssistResponse":
    """Call LLM via Anthropic API with structured output.

    Uses AsyncAnthropic for true async concurrency. Supports both native
    Anthropic and Anthropic-compatible providers (e.g. Ollama) via
    ANTHROPIC_BASE_URL. The JSON schema is embedded in the system prompt
    for maximum compatibility.
    """
    from services.assist_schemas import AssistResponse  # noqa: PLC0415
    from services.assist_service import _SYSTEM_PROMPT, format_sliding_window  # noqa: PLC0415

    profile_block = _build_profile_context(profile)
    conversation_text = format_sliding_window(messages, previous_summary)

    model = os.getenv("ASSIST_MODEL", "claude-sonnet-4-5")
    client = anthropic.AsyncAnthropic(
        base_url=os.getenv("ANTHROPIC_BASE_URL") or None,
    )

    schema_json = json.dumps(AssistResponse.model_json_schema(), indent=2)
    system_content = [
        {
            "type": "text",
            "text": _SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": profile_block,
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": f"Respond with ONLY valid JSON (no markdown fences, no explanation) matching this schema:\n{schema_json}",
        },
    ]

    user_content = f"Analyze this customer conversation and provide assist outputs:\n\n{conversation_text}"

    response = await client.messages.create(
        model=model,
        max_tokens=8192,
        system=system_content,
        messages=[{"role": "user", "content": user_content}],
    )

    # Extract text from response — prefer text blocks, fall back to thinking blocks
    text_blocks = [b for b in response.content if b.type == "text"]
    if text_blocks:
        raw_text = text_blocks[0].text
    else:
        # Some models put everything in thinking blocks when max_tokens is tight
        thinking_blocks = [b for b in response.content if b.type == "thinking"]
        if not thinking_blocks:
            msg = f"No text or thinking content in response: {[b.type for b in response.content]}"
            raise ValueError(msg)
        raw_text = thinking_blocks[-1].thinking
    return AssistResponse.model_validate_json(_extract_json(raw_text))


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
