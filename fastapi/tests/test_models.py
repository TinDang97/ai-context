"""Tests for ORM models and infrastructure imports (TDD RED phase)."""
import pytest
from sqlalchemy import BigInteger, Text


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


class TestProcrastinateApp:
    """Procrastinate app must be correctly configured."""

    def test_procrastinate_app_importable(self):
        from procrastinate_app import app
        assert app is not None

    def test_procrastinate_app_has_five_import_paths(self):
        from procrastinate_app import app
        assert len(app.import_paths) == 5

    def test_procrastinate_app_has_ingest_import_path(self):
        from procrastinate_app import app
        assert "tasks.ingest" in app.import_paths

    def test_procrastinate_app_has_extraction_import_path(self):
        from procrastinate_app import app
        assert "tasks.extraction" in app.import_paths

    def test_procrastinate_app_has_assist_import_path(self):
        from procrastinate_app import app
        assert "tasks.assist" in app.import_paths

    def test_procrastinate_app_has_crm_import_path(self):
        from procrastinate_app import app
        assert "tasks.crm" in app.import_paths

    def test_procrastinate_app_has_langflow_import_path(self):
        from procrastinate_app import app
        assert "tasks.langflow" in app.import_paths


class TestNewRedisReplacementModels:
    """All 7 new ORM models for Redis replacement must be importable and have correct schema."""

    def test_conversation_buffer_importable(self):
        from db.models import ConversationBuffer
        assert ConversationBuffer is not None

    def test_conversation_meta_importable(self):
        from db.models import ConversationMeta
        assert ConversationMeta is not None

    def test_kv_cache_importable(self):
        from db.models import KvCache
        assert KvCache is not None

    def test_webhook_dedup_importable(self):
        from db.models import WebhookDedup
        assert WebhookDedup is not None

    def test_langflow_correlation_importable(self):
        from db.models import LangflowCorrelation
        assert LangflowCorrelation is not None

    def test_langflow_result_importable(self):
        from db.models import LangflowResult
        assert LangflowResult is not None

    def test_assist_notification_importable(self):
        from db.models import AssistNotification
        assert AssistNotification is not None

    # ConversationBuffer columns
    def test_conversation_buffer_has_conversation_id_indexed(self):
        from db.models import ConversationBuffer
        col = ConversationBuffer.__table__.columns["conversation_id"]
        assert isinstance(col.type, Text)
        assert col.index is True
        assert col.nullable is False

    def test_conversation_buffer_has_message_json(self):
        from db.models import ConversationBuffer
        from sqlalchemy import JSON
        col = ConversationBuffer.__table__.columns["message"]
        assert isinstance(col.type, JSON)

    def test_conversation_buffer_has_created_at(self):
        from db.models import ConversationBuffer
        columns = {c.name for c in ConversationBuffer.__table__.columns}
        assert "created_at" in columns

    def test_conversation_buffer_has_biginteger_pk(self):
        from db.models import ConversationBuffer
        col = ConversationBuffer.__table__.columns["id"]
        assert isinstance(col.type, BigInteger)
        assert col.primary_key is True

    # ConversationMeta columns
    def test_conversation_meta_has_conversation_id_pk(self):
        from db.models import ConversationMeta
        col = ConversationMeta.__table__.columns["conversation_id"]
        assert isinstance(col.type, Text)
        assert col.primary_key is True

    def test_conversation_meta_has_contact_id_channel(self):
        from db.models import ConversationMeta
        columns = {c.name for c in ConversationMeta.__table__.columns}
        assert "contact_id" in columns
        assert "channel" in columns

    def test_conversation_meta_has_email_name(self):
        from db.models import ConversationMeta
        columns = {c.name for c in ConversationMeta.__table__.columns}
        assert "email" in columns
        assert "name" in columns

    # KvCache columns
    def test_kv_cache_has_key_pk(self):
        from db.models import KvCache
        col = KvCache.__table__.columns["key"]
        assert isinstance(col.type, Text)
        assert col.primary_key is True

    def test_kv_cache_has_value_text(self):
        from db.models import KvCache
        col = KvCache.__table__.columns["value"]
        assert isinstance(col.type, Text)
        assert col.nullable is False

    def test_kv_cache_has_expires_at_nullable(self):
        from db.models import KvCache
        col = KvCache.__table__.columns["expires_at"]
        assert col.nullable is True

    # WebhookDedup columns
    def test_webhook_dedup_has_event_id_pk(self):
        from db.models import WebhookDedup
        col = WebhookDedup.__table__.columns["event_id"]
        assert isinstance(col.type, Text)
        assert col.primary_key is True

    def test_webhook_dedup_has_expires_at(self):
        from db.models import WebhookDedup
        col = WebhookDedup.__table__.columns["expires_at"]
        assert col.nullable is False

    def test_webhook_dedup_has_created_at(self):
        from db.models import WebhookDedup
        columns = {c.name for c in WebhookDedup.__table__.columns}
        assert "created_at" in columns

    # LangflowCorrelation columns
    def test_langflow_correlation_has_correlation_id_pk(self):
        from db.models import LangflowCorrelation
        col = LangflowCorrelation.__table__.columns["correlation_id"]
        assert isinstance(col.type, Text)
        assert col.primary_key is True

    def test_langflow_correlation_has_conversation_id_contact_id(self):
        from db.models import LangflowCorrelation
        columns = {c.name for c in LangflowCorrelation.__table__.columns}
        assert "conversation_id" in columns
        assert "contact_id" in columns

    def test_langflow_correlation_has_expires_at(self):
        from db.models import LangflowCorrelation
        col = LangflowCorrelation.__table__.columns["expires_at"]
        assert col.nullable is False

    # LangflowResult columns
    def test_langflow_result_has_correlation_id_pk(self):
        from db.models import LangflowResult
        col = LangflowResult.__table__.columns["correlation_id"]
        assert isinstance(col.type, Text)
        assert col.primary_key is True

    def test_langflow_result_has_conversation_id_contact_id(self):
        from db.models import LangflowResult
        columns = {c.name for c in LangflowResult.__table__.columns}
        assert "conversation_id" in columns
        assert "contact_id" in columns

    def test_langflow_result_has_result_json(self):
        from db.models import LangflowResult
        from sqlalchemy import JSON
        col = LangflowResult.__table__.columns["result"]
        assert isinstance(col.type, JSON)

    def test_langflow_result_has_expires_at(self):
        from db.models import LangflowResult
        col = LangflowResult.__table__.columns["expires_at"]
        assert col.nullable is False

    # AssistNotification columns
    def test_assist_notification_has_biginteger_pk(self):
        from db.models import AssistNotification
        col = AssistNotification.__table__.columns["id"]
        assert isinstance(col.type, BigInteger)
        assert col.primary_key is True

    def test_assist_notification_has_conversation_id_indexed(self):
        from db.models import AssistNotification
        col = AssistNotification.__table__.columns["conversation_id"]
        assert isinstance(col.type, Text)
        assert col.index is True
        assert col.nullable is False

    def test_assist_notification_has_payload_text(self):
        from db.models import AssistNotification
        col = AssistNotification.__table__.columns["payload"]
        assert isinstance(col.type, Text)
        assert col.nullable is False

    # UNLOGGED table args
    def test_conversation_buffer_is_unlogged(self):
        from db.models import ConversationBuffer
        prefixes = ConversationBuffer.__table_args__.get("prefixes", [])
        assert "UNLOGGED" in prefixes

    def test_conversation_meta_is_unlogged(self):
        from db.models import ConversationMeta
        prefixes = ConversationMeta.__table_args__.get("prefixes", [])
        assert "UNLOGGED" in prefixes

    def test_kv_cache_is_unlogged(self):
        from db.models import KvCache
        prefixes = KvCache.__table_args__.get("prefixes", [])
        assert "UNLOGGED" in prefixes

    def test_webhook_dedup_is_unlogged(self):
        from db.models import WebhookDedup
        prefixes = WebhookDedup.__table_args__.get("prefixes", [])
        assert "UNLOGGED" in prefixes

    def test_assist_notification_is_unlogged(self):
        from db.models import AssistNotification
        prefixes = AssistNotification.__table_args__.get("prefixes", [])
        assert "UNLOGGED" in prefixes

    def test_langflow_correlation_is_not_unlogged(self):
        """LangflowCorrelation is a regular table — correlation data matters."""
        from db.models import LangflowCorrelation
        table_args = getattr(LangflowCorrelation, "__table_args__", {})
        if isinstance(table_args, dict):
            prefixes = table_args.get("prefixes", [])
        elif isinstance(table_args, tuple):
            prefixes = next((a.get("prefixes", []) for a in table_args if isinstance(a, dict)), [])
        else:
            prefixes = []
        assert "UNLOGGED" not in prefixes

    def test_langflow_result_is_not_unlogged(self):
        """LangflowResult is a regular table — result data matters."""
        from db.models import LangflowResult
        table_args = getattr(LangflowResult, "__table_args__", {})
        if isinstance(table_args, dict):
            prefixes = table_args.get("prefixes", [])
        elif isinstance(table_args, tuple):
            prefixes = next((a.get("prefixes", []) for a in table_args if isinstance(a, dict)), [])
        else:
            prefixes = []
        assert "UNLOGGED" not in prefixes
