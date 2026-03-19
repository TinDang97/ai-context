"""PostgreSQL profile upsert service with merge semantics.

Handles one-row-per-contact persistence with:
- key_facts: append + exact dedup + cap at 20 (FIFO)
- channel_history: append only
- conversation_count: increment
- name, sentiment, intent, issue_category: overwrite with latest
"""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import CustomerProfile, FailedExtraction
from services.gemini_extractor import ExtractionResult


async def upsert_customer_profile(
    session: AsyncSession,
    extraction: ExtractionResult,
    contact_id: str,
    conversation_id: str,
    channel: str,
    contact_meta: dict,
) -> None:
    """Upsert a customer profile with merge semantics.

    Fetches the existing row by chatwoot_contact_id. If found, updates
    scalar fields and merges list fields (key_facts dedup+cap, channel_history append).
    If not found, inserts a new row.

    Args:
        session: Async SQLAlchemy session (caller manages commit).
        extraction: Validated ExtractionResult from Gemini/Langflow.
        contact_id: Chatwoot contact ID (unique key).
        conversation_id: Chatwoot conversation ID for channel_history entry.
        channel: Channel type string (e.g. "web", "email").
        contact_meta: Dict with optional "email" and "phone" keys.
    """
    now = datetime.now(timezone.utc)

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == str(contact_id))
    )
    profile = result.scalar_one_or_none()

    channel_entry = {
        "channel": channel,
        "conversation_id": conversation_id,
        "timestamp": now.isoformat(),
    }

    if profile is not None:
        # Update scalar fields with latest extraction values
        profile.name = extraction.name
        profile.intent = extraction.intent
        profile.issue_category = extraction.issue_category
        profile.sentiment = extraction.sentiment
        profile.last_seen = now
        profile.conversation_count = (profile.conversation_count or 0) + 1

        # Update email/phone from contact_meta only if provided and not already set
        if contact_meta.get("email") and not profile.email:
            profile.email = contact_meta["email"]
        if contact_meta.get("phone") and not profile.phone:
            profile.phone = contact_meta["phone"]

        # Merge key_facts: append new, deduplicate by exact match, keep last 20 (FIFO)
        existing_facts: list[str] = list(profile.key_facts or [])
        for fact in extraction.key_facts:
            if fact not in existing_facts:
                existing_facts.append(fact)
        # Cap at 20 — remove oldest entries first
        if len(existing_facts) > 20:
            existing_facts = existing_facts[len(existing_facts) - 20 :]
        profile.key_facts = existing_facts

        # Append to channel_history
        existing_history: list[dict] = list(profile.channel_history or [])
        existing_history.append(channel_entry)
        profile.channel_history = existing_history

    else:
        # Insert new profile
        profile = CustomerProfile(
            chatwoot_contact_id=contact_id,
            name=extraction.name,
            intent=extraction.intent,
            issue_category=extraction.issue_category,
            sentiment=extraction.sentiment,
            key_facts=list(extraction.key_facts),
            channel_history=[channel_entry],
            conversation_count=1,
            email=contact_meta.get("email") or None,
            phone=contact_meta.get("phone") or None,
            first_seen=now,
            last_seen=now,
        )
        session.add(profile)


async def store_failed_extraction(
    session: AsyncSession,
    conversation_id: str,
    contact_id: str,
    raw_text: str,
    error_message: str,
    channel: str,
) -> None:
    """Store a failed extraction in the failed_extractions safety-net table.

    Args:
        session: Async SQLAlchemy session (caller manages commit).
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID.
        raw_text: Raw conversation text that failed extraction.
        error_message: Error description from the failed extraction attempt.
        channel: Channel type string.
    """
    record = FailedExtraction(
        conversation_id=conversation_id,
        contact_id=contact_id,
        raw_text=raw_text,
        error_message=error_message,
        channel=channel,
    )
    session.add(record)
