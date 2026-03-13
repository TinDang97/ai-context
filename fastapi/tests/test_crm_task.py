"""Unit tests for the CRM Celery task (tasks/crm.py).

Tests verify:
- enrich_crm_contact is on the 'crm' queue
- Success path: profile loaded from DB, person found, patch called
- No person found: task completes without calling patch
- No profile in DB: task completes with warning log (no crash)
- Idempotent retry: Redis dedup key set => task skips CRM write
- No API key: TWENTY_API_KEY empty => task returns early without HTTP calls
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import fakeredis.aioredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, CustomerProfile


# ---------------------------------------------------------------------------
# In-memory DB fixture (same pattern as test_profile_upsert.py)
# ---------------------------------------------------------------------------


@pytest.fixture
async def db_session():
    """Async SQLite in-memory session with tables created."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as s:
        yield s

    await engine.dispose()


@pytest.fixture
async def db_session_factory():
    """Provide both an async session factory and a session for test setup."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helper: insert a CustomerProfile into in-memory DB
# ---------------------------------------------------------------------------


async def _insert_profile(session: AsyncSession, **kwargs) -> CustomerProfile:
    defaults = {
        "chatwoot_contact_id": 101,
        "name": "Bob Jones",
        "email": "bob@example.com",
        "sentiment": "positive",
        "issue_category": "support",
        "conversation_count": 4,
    }
    defaults.update(kwargs)
    profile = CustomerProfile(**defaults)
    session.add(profile)
    await session.commit()
    await session.refresh(profile)
    return profile


# ---------------------------------------------------------------------------
# test_crm_queue_name
# ---------------------------------------------------------------------------


def test_crm_queue_name():
    """enrich_crm_contact task is registered on the 'crm' queue."""
    from tasks.crm import enrich_crm_contact
    assert enrich_crm_contact.queue == "crm"


# ---------------------------------------------------------------------------
# test_enrich_crm_contact_success
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enrich_crm_contact_success(db_session_factory):
    """Success path: loads profile, finds Twenty person, calls patch_twenty_person."""
    # Insert a profile in the in-memory DB
    async with db_session_factory() as session:
        await _insert_profile(session, chatwoot_contact_id=101)

    redis = fakeredis.aioredis.FakeRedis()

    with (
        patch.dict("os.environ", {"TWENTY_API_KEY": "test-key"}, clear=False),
        patch("tasks.crm.aioredis") as mock_aioredis,
        patch("tasks.crm.async_session", db_session_factory),
        patch(
            "tasks.crm.find_twenty_person_by_email",
            new=AsyncMock(return_value="person-uuid-001"),
        ) as mock_find,
        patch(
            "tasks.crm.patch_twenty_person",
            new=AsyncMock(),
        ) as mock_patch,
    ):
        mock_aioredis.from_url = MagicMock(return_value=redis)

        from tasks.crm import _run_crm_enrich

        mock_task = MagicMock()
        mock_task.request.retries = 0
        mock_task.max_retries = 3

        await _run_crm_enrich(mock_task, conversation_id=1001, contact_id=101, channel="web")

    mock_find.assert_called_once_with("bob@example.com")
    mock_patch.assert_called_once()
    patch_args = mock_patch.call_args[1]
    assert patch_args["person_id"] == "person-uuid-001"
    assert patch_args["conversation_id"] == 1001
    assert patch_args["channel"] == "web"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_enrich_crm_contact_no_person
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enrich_crm_contact_no_person(db_session_factory):
    """find_twenty_person_by_email returns None => task completes without calling patch."""
    async with db_session_factory() as session:
        await _insert_profile(session, chatwoot_contact_id=202)

    redis = fakeredis.aioredis.FakeRedis()

    with (
        patch.dict("os.environ", {"TWENTY_API_KEY": "test-key"}, clear=False),
        patch("tasks.crm.aioredis") as mock_aioredis,
        patch("tasks.crm.async_session", db_session_factory),
        patch(
            "tasks.crm.find_twenty_person_by_email",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "tasks.crm.patch_twenty_person",
            new=AsyncMock(),
        ) as mock_patch,
    ):
        mock_aioredis.from_url = MagicMock(return_value=redis)

        from tasks.crm import _run_crm_enrich

        mock_task = MagicMock()
        mock_task.request.retries = 0
        mock_task.max_retries = 3

        await _run_crm_enrich(mock_task, conversation_id=2002, contact_id=202, channel="web")

    mock_patch.assert_not_called()
    await redis.aclose()


# ---------------------------------------------------------------------------
# test_enrich_crm_contact_no_profile
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_enrich_crm_contact_no_profile(db_session_factory):
    """No CustomerProfile in DB for contact_id => task completes without crash."""
    redis = fakeredis.aioredis.FakeRedis()

    with (
        patch.dict("os.environ", {"TWENTY_API_KEY": "test-key"}, clear=False),
        patch("tasks.crm.aioredis") as mock_aioredis,
        patch("tasks.crm.async_session", db_session_factory),
        patch(
            "tasks.crm.find_twenty_person_by_email",
            new=AsyncMock(return_value="person-uuid-001"),
        ),
        patch(
            "tasks.crm.patch_twenty_person",
            new=AsyncMock(),
        ) as mock_patch,
    ):
        mock_aioredis.from_url = MagicMock(return_value=redis)

        from tasks.crm import _run_crm_enrich

        mock_task = MagicMock()
        mock_task.request.retries = 0
        mock_task.max_retries = 3

        # contact_id=999 does not exist in the empty DB
        await _run_crm_enrich(mock_task, conversation_id=3003, contact_id=999, channel="web")

    mock_patch.assert_not_called()
    await redis.aclose()


# ---------------------------------------------------------------------------
# test_idempotent_on_retry
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_idempotent_on_retry(db_session_factory):
    """Redis dedup key already set => task skips CRM write entirely."""
    async with db_session_factory() as session:
        await _insert_profile(session, chatwoot_contact_id=303)

    redis = fakeredis.aioredis.FakeRedis()
    # Pre-set the dedup key as if this conversation was already enriched
    await redis.set("crm:enriched:4004", "1", ex=86400)

    with (
        patch.dict("os.environ", {"TWENTY_API_KEY": "test-key"}, clear=False),
        patch("tasks.crm.aioredis") as mock_aioredis,
        patch("tasks.crm.async_session", db_session_factory),
        patch(
            "tasks.crm.find_twenty_person_by_email",
            new=AsyncMock(return_value="person-uuid-001"),
        ) as mock_find,
        patch(
            "tasks.crm.patch_twenty_person",
            new=AsyncMock(),
        ) as mock_patch,
    ):
        mock_aioredis.from_url = MagicMock(return_value=redis)

        from tasks.crm import _run_crm_enrich

        mock_task = MagicMock()
        mock_task.request.retries = 0
        mock_task.max_retries = 3

        await _run_crm_enrich(mock_task, conversation_id=4004, contact_id=303, channel="web")

    mock_find.assert_not_called()
    mock_patch.assert_not_called()
    await redis.aclose()


# ---------------------------------------------------------------------------
# test_no_api_key_skips
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_api_key_skips(db_session_factory):
    """TWENTY_API_KEY is empty string => task returns early without any HTTP calls."""
    redis = fakeredis.aioredis.FakeRedis()

    with (
        patch.dict("os.environ", {"TWENTY_API_KEY": ""}, clear=False),
        patch("tasks.crm.aioredis") as mock_aioredis,
        patch("tasks.crm.async_session", db_session_factory),
        patch(
            "tasks.crm.find_twenty_person_by_email",
            new=AsyncMock(return_value="person-uuid-001"),
        ) as mock_find,
        patch(
            "tasks.crm.patch_twenty_person",
            new=AsyncMock(),
        ) as mock_patch,
    ):
        mock_aioredis.from_url = MagicMock(return_value=redis)

        from tasks.crm import _run_crm_enrich

        mock_task = MagicMock()
        mock_task.request.retries = 0
        mock_task.max_retries = 3

        await _run_crm_enrich(mock_task, conversation_id=5005, contact_id=101, channel="web")

    mock_find.assert_not_called()
    mock_patch.assert_not_called()
    await redis.aclose()
