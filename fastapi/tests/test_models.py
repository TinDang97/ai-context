"""Tests for ORM models and infrastructure imports (TDD RED phase)."""
import pytest


class TestCustomerProfileModel:
    """CustomerProfile model must have all required fields."""

    def test_customer_profile_importable(self):
        from db.models import CustomerProfile
        assert CustomerProfile is not None

    def test_customer_profile_has_id_column(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "id" in columns

    def test_customer_profile_has_chatwoot_contact_id_unique_indexed(self):
        from db.models import CustomerProfile
        col = CustomerProfile.__table__.columns["chatwoot_contact_id"]
        assert col.unique is True
        assert col.index is True
        assert col.nullable is False

    def test_customer_profile_has_name_column(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "name" in columns

    def test_customer_profile_has_email_and_phone(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "email" in columns
        assert "phone" in columns

    def test_customer_profile_has_sentiment_column(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "sentiment" in columns

    def test_customer_profile_has_intent_and_issue_category(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "intent" in columns
        assert "issue_category" in columns

    def test_customer_profile_has_key_facts_json(self):
        from db.models import CustomerProfile
        from sqlalchemy import JSON
        col = CustomerProfile.__table__.columns["key_facts"]
        assert isinstance(col.type, JSON)

    def test_customer_profile_has_channel_history_json(self):
        from db.models import CustomerProfile
        from sqlalchemy import JSON
        col = CustomerProfile.__table__.columns["channel_history"]
        assert isinstance(col.type, JSON)

    def test_customer_profile_has_conversation_count(self):
        from db.models import CustomerProfile
        col = CustomerProfile.__table__.columns["conversation_count"]
        assert col.default.arg == 0

    def test_customer_profile_has_first_seen_and_last_seen(self):
        from db.models import CustomerProfile
        columns = {c.name for c in CustomerProfile.__table__.columns}
        assert "first_seen" in columns
        assert "last_seen" in columns


class TestFailedExtractionModel:
    """FailedExtraction model must have all required fields."""

    def test_failed_extraction_importable(self):
        from db.models import FailedExtraction
        assert FailedExtraction is not None

    def test_failed_extraction_has_conversation_id_indexed(self):
        from db.models import FailedExtraction
        col = FailedExtraction.__table__.columns["conversation_id"]
        assert col.index is True
        assert col.nullable is False

    def test_failed_extraction_has_contact_id(self):
        from db.models import FailedExtraction
        col = FailedExtraction.__table__.columns["contact_id"]
        assert col.nullable is False

    def test_failed_extraction_has_raw_text(self):
        from db.models import FailedExtraction
        col = FailedExtraction.__table__.columns["raw_text"]
        assert col.nullable is False

    def test_failed_extraction_has_error_message_and_channel(self):
        from db.models import FailedExtraction
        columns = {c.name for c in FailedExtraction.__table__.columns}
        assert "error_message" in columns
        assert "channel" in columns

    def test_failed_extraction_has_created_at(self):
        from db.models import FailedExtraction
        columns = {c.name for c in FailedExtraction.__table__.columns}
        assert "created_at" in columns


class TestStringIDModels:
    """ORM models must accept string IDs (UUIDs) for platform-agnostic ingestion."""

    @pytest.mark.asyncio
    async def test_failed_extraction_accepts_string_conversation_id(self):
        """FailedExtraction stores string conversation_id without type error."""
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.ext.asyncio import AsyncSession
        from db.models import Base, FailedExtraction

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            record = FailedExtraction(
                conversation_id="uuid-abc-123",
                contact_id="uuid-xyz-456",
                raw_text="test conversation text",
                error_message="test error",
                channel="chat",
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            assert record.conversation_id == "uuid-abc-123"
            assert record.contact_id == "uuid-xyz-456"

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_customer_profile_accepts_string_chatwoot_contact_id(self):
        """CustomerProfile stores string chatwoot_contact_id without type error."""
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.ext.asyncio import AsyncSession
        from db.models import Base, CustomerProfile

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            profile = CustomerProfile(
                chatwoot_contact_id="uuid-abc-123",
                name="Test User",
                sentiment="neutral",
                key_facts=[],
                channel_history=[],
                conversation_count=1,
            )
            session.add(profile)
            await session.commit()
            await session.refresh(profile)
            assert profile.chatwoot_contact_id == "uuid-abc-123"

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_integer_ids_work_when_passed_as_strings(self):
        """Legacy integer IDs (e.g., 789) still work when passed as strings ('789')."""
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.ext.asyncio import AsyncSession
        from db.models import Base, FailedExtraction

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with async_session() as session:
            record = FailedExtraction(
                conversation_id="789",
                contact_id="42",
                raw_text="legacy id test",
                error_message=None,
                channel="web",
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)
            assert record.conversation_id == "789"
            assert record.contact_id == "42"

        await engine.dispose()

    def test_failed_extraction_conversation_id_is_string_type(self):
        """FailedExtraction.conversation_id column uses String type, not Integer."""
        from sqlalchemy import String
        from db.models import FailedExtraction
        col = FailedExtraction.__table__.columns["conversation_id"]
        assert isinstance(col.type, String)

    def test_failed_extraction_contact_id_is_string_type(self):
        """FailedExtraction.contact_id column uses String type, not Integer."""
        from sqlalchemy import String
        from db.models import FailedExtraction
        col = FailedExtraction.__table__.columns["contact_id"]
        assert isinstance(col.type, String)

    def test_customer_profile_chatwoot_contact_id_is_string_type(self):
        """CustomerProfile.chatwoot_contact_id column uses String type, not Integer."""
        from sqlalchemy import String
        from db.models import CustomerProfile
        col = CustomerProfile.__table__.columns["chatwoot_contact_id"]
        assert isinstance(col.type, String)


class TestAsyncEngine:
    """Async engine and session factory must be importable."""

    def test_async_engine_importable(self):
        from db.engine import async_engine
        assert async_engine is not None

    def test_async_session_importable(self):
        from db.engine import async_session
        assert async_session is not None


class TestCeleryApp:
    """Celery app must be correctly configured."""

    def test_celery_importable(self):
        from celery_app import celery
        assert celery is not None

    def test_celery_has_broker_configured(self):
        from celery_app import celery
        assert celery.conf.broker_url is not None
        assert "redis" in celery.conf.broker_url

    def test_celery_has_ingest_queue_route(self):
        from celery_app import celery
        routes = celery.conf.task_routes
        assert any("ingest" in str(k) for k in routes)

    def test_celery_has_extraction_queue_route(self):
        from celery_app import celery
        routes = celery.conf.task_routes
        assert any("extraction" in str(k) for k in routes)

    def test_celery_task_serializer_is_json(self):
        from celery_app import celery
        assert celery.conf.task_serializer == "json"

    def test_celery_acks_late(self):
        from celery_app import celery
        assert celery.conf.task_acks_late is True
