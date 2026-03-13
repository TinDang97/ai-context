"""Celery CRM enrichment task.

Provides:
- enrich_crm_contact: Celery task on the crm queue that reads the CustomerProfile
  from DB and writes enriched attributes to the matching Twenty CRM person.

Design decisions:
- asyncio.run() bridges sync Celery worker -> async httpx calls (same pattern as assist.py)
- Guard clause: if TWENTY_API_KEY is empty, log warning and return (silent skip)
- Redis deduplication: key crm:enriched:{conversation_id} prevents double-writes on retry
- On httpx.HTTPStatusError: retry with exponential backoff (10s * 3^retries)
- After max retries: log error and return (CRM writes must not block)
- Task is on crm queue exclusively — never touches extraction or assist queues
"""
import asyncio
import logging
import os

import httpx
import redis.asyncio as aioredis
from sqlalchemy import select

from celery_app import celery
from db.engine import async_session
from db.models import CustomerProfile
from services.crm_client import find_twenty_person_by_email, patch_twenty_person

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
_CRM_DEDUP_TTL = 86400  # 24 hours in seconds


@celery.task(
    name="tasks.crm.enrich_crm_contact",
    queue="crm",
    bind=True,
    max_retries=3,
    acks_late=True,
)
def enrich_crm_contact(self, conversation_id: str, contact_id: str, channel: str) -> None:
    """Celery entry point: enrich a Twenty CRM contact after conversation extraction.

    Reads the CustomerProfile from DB for the given contact_id, finds the
    corresponding Twenty person by email, and patches their record with enriched
    attributes (tier, sentiment, issue category, conversation URL).

    Silently skips if:
    - TWENTY_API_KEY env var is empty
    - Redis dedup key already set (conversation already enriched)
    - No CustomerProfile found in DB for the contact
    - No matching Twenty person found for the contact's email

    On httpx.HTTPStatusError: retries up to max_retries with exponential backoff.
    After max retries, logs error and returns (does not raise).

    Args:
        conversation_id: Chatwoot conversation ID (used for dedup key + URL).
        contact_id: Chatwoot contact ID (used to look up CustomerProfile).
        channel: Conversation channel (e.g., 'web', 'email').
    """
    asyncio.run(_run_crm_enrich(self, conversation_id, contact_id, channel))


async def _run_crm_enrich(task, conversation_id: str, contact_id: str, channel: str) -> None:
    """Async inner function: load profile, find person, patch CRM record."""
    # Guard clause: skip if no API key configured
    api_key = os.environ.get("TWENTY_API_KEY", "")
    if not api_key:
        logger.warning(
            "enrich_crm_contact: TWENTY_API_KEY is not set — skipping CRM enrichment"
        )
        return

    # Redis deduplication: skip if already enriched for this conversation
    redis_client = aioredis.from_url(_REDIS_URL)
    dedup_key = f"crm:enriched:{conversation_id}"

    try:
        already_done = await redis_client.get(dedup_key)
        if already_done:
            logger.info(
                "enrich_crm_contact: conversation %s already enriched — skipping",
                conversation_id,
            )
            return

        # Load CustomerProfile from DB
        async with async_session() as session:
            result = await session.execute(
                select(CustomerProfile).where(
                    CustomerProfile.chatwoot_contact_id == contact_id
                )
            )
            profile = result.scalar_one_or_none()

        if profile is None:
            logger.warning(
                "enrich_crm_contact: no profile found for contact %s — skipping",
                contact_id,
            )
            return

        # Look up the Twenty person by email
        person_id = await find_twenty_person_by_email(profile.email)
        if person_id is None:
            logger.info(
                "enrich_crm_contact: no Twenty person found for email %s — skipping",
                profile.email,
            )
            return

        # Patch the Twenty person with enriched attributes
        try:
            await patch_twenty_person(
                person_id=person_id,
                profile=profile,
                conversation_id=conversation_id,
                channel=channel,
            )
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "enrich_crm_contact: HTTP error patching person for conversation %s "
                "(attempt %d/%d): %s",
                conversation_id,
                task.request.retries + 1,
                task.max_retries + 1,
                exc,
            )
            if task.request.retries < task.max_retries:
                countdown = 10 * (3 ** task.request.retries)
                raise task.retry(exc=exc, countdown=countdown)
            # Max retries exhausted — log and return cleanly (CRM writes must not block)
            logger.error(
                "enrich_crm_contact: max retries exceeded for conversation %s — giving up",
                conversation_id,
            )
            return

        # Set dedup key after successful write (24h TTL)
        await redis_client.set(dedup_key, "1", ex=_CRM_DEDUP_TTL)

        logger.info(
            "enrich_crm_contact: successfully enriched Twenty person %s for conversation %s",
            person_id,
            conversation_id,
        )

    finally:
        await redis_client.aclose()
