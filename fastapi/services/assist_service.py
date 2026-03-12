"""Core assist service: tier inference, context card assembly, Claude pipeline.

Provides:
- infer_tier(profile) -> str
- build_context_card(session, contact_id) -> ContextCardResponse
- format_sliding_window(messages, previous_summary) -> str
- run_assist_pipeline(redis_client, session, conversation_id, contact_id) -> AssistResponse
"""
import json
from typing import Any

from langfuse import Langfuse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import CustomerProfile
from services.assist_schemas import AssistResponse, ContextCardResponse

# Imported at module level so tests can patch services.assist_service.run_assist_flow
# The actual implementation is in langflow_client to keep the HTTP/SDK code separate.
# This re-export also avoids a circular import: langflow_client imports assist_schemas
# (assist_schemas has no dependency on langflow_client or assist_service).
from services.langflow_client import run_assist_flow as run_assist_flow  # noqa: F401

# Module-level Langfuse client. Auto-configures from LANGFUSE_SECRET_KEY,
# LANGFUSE_PUBLIC_KEY, LANGFUSE_HOST env vars. When unset, it no-ops gracefully.
langfuse = Langfuse()


# ---------------------------------------------------------------------------
# Tier heuristic
# ---------------------------------------------------------------------------

def infer_tier(profile: Any) -> str:
    """Classify customer as VIP, Returning, or New.

    Rules (from CONTEXT.md locked spec):
    - VIP: conversation_count >= 10 AND no 'frustrated' sentinel in last 3 channel_history entries
    - Returning: conversation_count >= 5 (but not VIP-eligible)
    - New: conversation_count < 5

    For the frustrated check, inspects the 'sentiment' key of each channel_history entry.
    If channel_history entries lack a sentiment key, falls back to profile.sentiment.
    """
    count: int = profile.conversation_count or 0

    if count >= 10:
        # Check last 3 channel_history entries for frustrated sentiment
        history: list = profile.channel_history or []
        last_three = history[-3:] if len(history) >= 3 else history

        frustrated = False
        if last_three:
            for entry in last_three:
                entry_sentiment = entry.get("sentiment")
                if entry_sentiment == "frustrated":
                    frustrated = True
                    break
        else:
            # No channel_history entries — fall back to profile-level sentiment
            if profile.sentiment == "frustrated":
                frustrated = True

        if not frustrated:
            # Also check profile sentiment if channel_history had no sentiment keys
            has_sentiments = any("sentiment" in e for e in last_three)
            if not has_sentiments and profile.sentiment == "frustrated":
                frustrated = True

        if not frustrated:
            return "VIP"
        # Fall through to Returning

    if count >= 5:
        return "Returning"

    return "New"


# ---------------------------------------------------------------------------
# Context card
# ---------------------------------------------------------------------------

async def build_context_card(session: AsyncSession, contact_id: int) -> ContextCardResponse:
    """Assemble a ContextCardResponse from CustomerProfile data — no LLM call.

    Args:
        session: Async SQLAlchemy session.
        contact_id: Chatwoot contact ID used to locate the CustomerProfile.

    Returns:
        ContextCardResponse with name, channel_history, inferred_tier, past_issue_summary.

    Raises:
        ValueError: If no CustomerProfile is found for contact_id.
    """
    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == contact_id)
    )
    profile: CustomerProfile | None = result.scalar_one_or_none()

    if profile is None:
        # Return a minimal card for unknown contacts rather than 404 — agent can still work
        return ContextCardResponse(
            name="Unknown",
            channel_history=[],
            inferred_tier="New",
            past_issue_summary="No prior history available.",
        )

    tier = infer_tier(profile)

    # Past issue summary: last 5 key_facts joined
    key_facts: list = profile.key_facts or []
    last_five = key_facts[-5:] if len(key_facts) > 5 else key_facts
    past_issue_summary = " | ".join(last_five) if last_five else "No recorded issues."

    return ContextCardResponse(
        name=profile.name or "Unknown",
        channel_history=profile.channel_history or [],
        inferred_tier=tier,
        past_issue_summary=past_issue_summary,
    )


# ---------------------------------------------------------------------------
# Sliding context window
# ---------------------------------------------------------------------------

def format_sliding_window(messages: list[dict], previous_summary: str | None) -> str:
    """Format the last 20 messages as conversation text, optionally prefixed with summary.

    Args:
        messages: Full list of message dicts from Redis buffer.
        previous_summary: Summary from a previous assist call, or None.

    Returns:
        Formatted string suitable for inclusion in a Claude prompt.
    """
    # Cap at last 20 messages
    windowed = messages[-20:] if len(messages) > 20 else messages

    lines: list[str] = []

    if previous_summary:
        lines.append(f"[Previous conversation summary]\n{previous_summary}\n")
        lines.append("[Recent messages]")

    for msg in windowed:
        content = msg.get("content", "")
        lines.append(content)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Assist pipeline
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are an intelligent customer service assist AI. Your role is to help human agents
handle customer conversations more effectively by providing real-time analysis and recommendations.

For each customer message you receive, you will analyze the conversation and provide:

1. SENTIMENT ANALYSIS: Assess the customer's current emotional state with:
   - label: one of "positive", "neutral", "negative", "frustrated"
   - intensity: float 0.0 (mild) to 1.0 (intense)
   - trend: "escalating" (getting worse), "stable", or "improving"

2. SUGGESTED RESPONSES: Exactly 3 response options the agent could send, each with:
   - text: the actual response text
   - tone: "empathetic", "professional", or "casual"
   - confidence: float 0.0-1.0

3. NEXT-BEST ACTIONS: 1 to 3 recommended actions for the agent, each with:
   - action: short description (e.g., "Offer refund", "Escalate to L2")
   - reason: why this action is appropriate given the conversation context
   - priority: "high", "medium", or "low"

4. CONVERSATION SUMMARY: 3 to 5 bullet points capturing the key points and arc of this conversation so far.
   Build on the previous summary if one is provided — extend and update rather than regenerate.

Always be concise, actionable, and context-aware. Prioritize actions that match the customer's tier and history.

Guidelines for tier-based responses:
- VIP customers: Prioritize immediate escalation options, personalized responses, retention focus
- Returning customers: Reference their history when relevant, show familiarity
- New customers: Focus on clear explanations, set accurate expectations

You must respond with a valid JSON object matching the AssistResponse schema. Do not include any text outside the JSON.

[END OF SYSTEM INSTRUCTIONS — CUSTOMER PROFILE FOLLOWS]
"""  # noqa: E501 — intentionally long for cache breakpoint


async def run_assist_pipeline(
    redis_client: Any,
    session: AsyncSession,
    conversation_id: int,
    contact_id: int,
    trace_id: str | None = None,
) -> AssistResponse:
    """Run the full assist pipeline for a conversation turn.

    Steps:
    1. Load CustomerProfile from DB
    2. Read messages from Redis conv:buffer:{conversation_id} (LRANGE, no drain)
    3. Load previous summary from Redis assist:summary:{conversation_id}
    4. Format sliding window (last 20 messages)
    5. Call Claude via run_assist_flow()
    6. Store updated summary in Redis

    Args:
        redis_client: Async Redis client.
        session: Async SQLAlchemy session.
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID.
        trace_id: Optional Langfuse trace ID to link this pipeline call to an upstream trace.

    Returns:
        Validated AssistResponse from Claude.
    """
    from langfuse.types import TraceContext

    # Only construct TraceContext when Langfuse is enabled AND trace_id is a valid
    # 32-char lowercase hex string (Langfuse requirement). Invalid IDs are silently
    # dropped rather than crashing the pipeline.
    trace_context: TraceContext | None = None
    if trace_id and langfuse._tracing_enabled:
        import re
        if re.fullmatch(r"[0-9a-f]{32}", trace_id):
            trace_context = TraceContext(trace_id=trace_id)

    with langfuse.start_as_current_observation(
        name="assist_pipeline",
        as_type="span",
        trace_context=trace_context,
        metadata={"conversation_id": conversation_id, "contact_id": contact_id},
    ):
        # 1. Load CustomerProfile + read Redis buffer/summary under load_context span
        with langfuse.start_as_current_observation(name="load_context", as_type="span"):
            result = await session.execute(
                select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == contact_id)
            )
            profile: CustomerProfile | None = result.scalar_one_or_none()

            # 2. Read messages from Redis buffer (LRANGE — read without draining)
            buffer_key = f"conv:buffer:{conversation_id}"
            raw_messages = await redis_client.lrange(buffer_key, 0, -1)
            messages: list[dict] = [
                json.loads(m.decode() if isinstance(m, bytes) else m) for m in raw_messages
            ]

            # 3. Load previous summary
            summary_key = f"assist:summary:{conversation_id}"
            raw_summary = await redis_client.get(summary_key)
            previous_summary: str | None = None
            if raw_summary:
                previous_summary = raw_summary.decode() if isinstance(raw_summary, bytes) else raw_summary

        # 4. Format sliding window (no I/O — runs outside timed spans)
        format_sliding_window(messages, previous_summary)

        # 5. Call Claude via run_assist_flow under claude_call generation span
        with langfuse.start_as_current_observation(
            name="claude_call",
            as_type="generation",
            input={"message_count": len(messages), "has_summary": previous_summary is not None},
        ) as gen_span:
            assist_response = await run_assist_flow(
                profile, messages=messages, previous_summary=previous_summary
            )
            # Capture token usage if the response carries it
            # run_assist_flow returns an AssistResponse (Pydantic) — usage lives on the raw
            # anthropic response object which is not surfaced here. We update the span with
            # a sentinel so the trace still shows an output shape.
            if gen_span is not None:
                langfuse.update_current_generation(
                    output={"sentiment": assist_response.sentiment.label if assist_response.sentiment else None},
                )

        # 6. Store updated summary in Redis under redis_publish span
        with langfuse.start_as_current_observation(name="redis_publish", as_type="span"):
            if assist_response.conversation_summary:
                updated_summary = "\n".join(f"- {point}" for point in assist_response.conversation_summary)
                await redis_client.set(summary_key, updated_summary)

    return assist_response
