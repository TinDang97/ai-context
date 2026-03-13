"""Integration tests for profile upsert service using SQLite in-memory DB."""
from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, CustomerProfile, FailedExtraction
from services.gemini_extractor import ExtractionResult
from services.profile_upsert import store_failed_extraction, upsert_customer_profile


# --- Test engine and session setup ---

@pytest.fixture
async def session():
    """Provide an async SQLite in-memory session with tables created."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as s:
        yield s

    await engine.dispose()


# --- Helper fixtures ---

def make_extraction(**overrides) -> ExtractionResult:
    defaults = {
        "name": "Alice Smith",
        "intent": "get refund",
        "issue_category": "billing",
        "sentiment": "frustrated",
        "key_facts": ["Customer was overcharged.", "Invoice date is March 1."],
    }
    defaults.update(overrides)
    return ExtractionResult(**defaults)


# --- Tests ---


@pytest.mark.asyncio
async def test_first_upsert_creates_new_row(session: AsyncSession):
    """First extraction for a contact creates a new CustomerProfile row."""
    extraction = make_extraction()
    await upsert_customer_profile(
        session=session,
        extraction=extraction,
        contact_id=101,
        conversation_id=1001,
        channel="web",
        contact_meta={"email": "alice@example.com", "phone": "555-1234"},
    )
    await session.commit()

    from sqlalchemy import select

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 101)
    )
    profile = result.scalar_one()

    assert profile.name == "Alice Smith"
    assert profile.intent == "get refund"
    assert profile.issue_category == "billing"
    assert profile.sentiment == "frustrated"
    assert "Customer was overcharged." in profile.key_facts
    assert profile.conversation_count == 1
    assert profile.email == "alice@example.com"
    assert profile.phone == "555-1234"
    assert profile.first_seen is not None
    assert profile.last_seen is not None


@pytest.mark.asyncio
async def test_second_upsert_updates_existing_row_no_duplicate(session: AsyncSession):
    """Second extraction for same contact_id updates existing row — no duplicate created."""
    extraction1 = make_extraction(sentiment="neutral")
    await upsert_customer_profile(
        session=session,
        extraction=extraction1,
        contact_id=102,
        conversation_id=1002,
        channel="email",
        contact_meta={},
    )
    await session.commit()

    extraction2 = make_extraction(sentiment="positive", name="Alice Updated")
    await upsert_customer_profile(
        session=session,
        extraction=extraction2,
        contact_id=102,
        conversation_id=1003,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    from sqlalchemy import select, func

    count_result = await session.execute(
        select(func.count()).where(CustomerProfile.chatwoot_contact_id == 102)
    )
    count = count_result.scalar()
    assert count == 1

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 102)
    )
    profile = result.scalar_one()
    assert profile.name == "Alice Updated"
    assert profile.sentiment == "positive"
    assert profile.conversation_count == 2


@pytest.mark.asyncio
async def test_key_facts_append_deduplicate_cap_at_20(session: AsyncSession):
    """key_facts are appended across upserts, deduplicated by exact match, capped at 20 (FIFO)."""
    # Start with 18 existing facts
    existing_facts = [f"Fact {i}." for i in range(1, 19)]
    extraction1 = make_extraction(key_facts=existing_facts[:5])
    await upsert_customer_profile(
        session=session,
        extraction=extraction1,
        contact_id=103,
        conversation_id=1004,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    # Manually set key_facts to simulate 18 accumulated facts
    from sqlalchemy import select

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 103)
    )
    profile = result.scalar_one()
    profile.key_facts = existing_facts  # 18 facts
    await session.commit()

    # Second upsert with 3 new facts (2 unique + 1 duplicate)
    new_facts = ["Fact 1.", "New Fact A.", "New Fact B."]  # "Fact 1." already exists
    extraction2 = make_extraction(key_facts=new_facts)
    await upsert_customer_profile(
        session=session,
        extraction=extraction2,
        contact_id=103,
        conversation_id=1005,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 103)
    )
    profile = result.scalar_one()

    # Should have 20 facts (18 + 2 new unique, "Fact 1." deduplicated, oldest removed)
    assert len(profile.key_facts) == 20
    # "Fact 1." should not be duplicated
    assert profile.key_facts.count("Fact 1.") == 1
    # New unique facts present
    assert "New Fact A." in profile.key_facts
    assert "New Fact B." in profile.key_facts


@pytest.mark.asyncio
async def test_channel_history_appended(session: AsyncSession):
    """channel_history entries are appended on each upsert."""
    extraction = make_extraction()
    await upsert_customer_profile(
        session=session,
        extraction=extraction,
        contact_id=104,
        conversation_id=2001,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    await upsert_customer_profile(
        session=session,
        extraction=extraction,
        contact_id=104,
        conversation_id=2002,
        channel="email",
        contact_meta={},
    )
    await session.commit()

    from sqlalchemy import select

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 104)
    )
    profile = result.scalar_one()

    assert len(profile.channel_history) == 2
    channels = [h["channel"] for h in profile.channel_history]
    assert "web" in channels
    assert "email" in channels
    conv_ids = [h["conversation_id"] for h in profile.channel_history]
    assert 2001 in conv_ids
    assert 2002 in conv_ids
    # Each entry must have a timestamp
    for entry in profile.channel_history:
        assert "timestamp" in entry


@pytest.mark.asyncio
async def test_conversation_count_increments(session: AsyncSession):
    """conversation_count increments with each upsert."""
    extraction = make_extraction()
    for i in range(3):
        await upsert_customer_profile(
            session=session,
            extraction=extraction,
            contact_id=105,
            conversation_id=3000 + i,
            channel="web",
            contact_meta={},
        )
        await session.commit()

    from sqlalchemy import select

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 105)
    )
    profile = result.scalar_one()
    assert profile.conversation_count == 3


@pytest.mark.asyncio
async def test_name_sentiment_issue_category_overwritten(session: AsyncSession):
    """name, sentiment, and issue_category are overwritten with latest extraction values."""
    extraction1 = make_extraction(
        name="Old Name", sentiment="neutral", issue_category="shipping"
    )
    await upsert_customer_profile(
        session=session,
        extraction=extraction1,
        contact_id=106,
        conversation_id=4001,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    extraction2 = make_extraction(
        name="New Name", sentiment="positive", issue_category="billing"
    )
    await upsert_customer_profile(
        session=session,
        extraction=extraction2,
        contact_id=106,
        conversation_id=4002,
        channel="web",
        contact_meta={},
    )
    await session.commit()

    from sqlalchemy import select

    result = await session.execute(
        select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == 106)
    )
    profile = result.scalar_one()
    assert profile.name == "New Name"
    assert profile.sentiment == "positive"
    assert profile.issue_category == "billing"


@pytest.mark.asyncio
async def test_store_failed_extraction(session: AsyncSession):
    """Failed extraction is stored in failed_extractions table."""
    await store_failed_extraction(
        session=session,
        conversation_id="9001",
        contact_id="201",
        raw_text="raw conversation content",
        error_message="Gemini API timeout",
        channel="web",
    )
    await session.commit()

    from sqlalchemy import select

    result = await session.execute(
        select(FailedExtraction).where(FailedExtraction.conversation_id == "9001")
    )
    record = result.scalar_one()

    assert record.contact_id == "201"
    assert record.raw_text == "raw conversation content"
    assert record.error_message == "Gemini API timeout"
    assert record.channel == "web"
