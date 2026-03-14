"""Add PostgreSQL replacement tables for Redis elimination.

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-14

Creates all 7 tables needed by Steps 1-6 of the Redis elimination migration:
  - conversation_buffer   (UNLOGGED) — replaces Redis LIST conv:buffer:*
  - conversation_meta     (UNLOGGED) — replaces Redis HASH conv:meta:*
  - kv_cache              (UNLOGGED) — replaces assist:last:*, assist:summary:*, assist:card:*,
                                        conv:timer:*, crm:enriched:*
  - webhook_dedup         (UNLOGGED) — replaces Redis SET NX webhook:dedup:*
  - langflow_correlation  (regular)  — replaces langflow:cb:*
  - langflow_result       (regular)  — replaces langflow:result:*
  - assist_notification   (UNLOGGED) — stores LISTEN/NOTIFY payloads (avoids 8KB limit)

This migration is purely additive — no existing tables or columns are modified.

UNLOGGED tables use raw op.execute() because Alembic's op.create_table() does not support
the UNLOGGED prefix. op.create_table() is used for the two regular tables.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all 7 PostgreSQL replacement tables for Redis elimination."""

    # ------------------------------------------------------------------
    # UNLOGGED tables: use raw SQL to preserve the UNLOGGED clause.
    # Alembic's op.create_table() silently drops non-standard prefixes.
    # ------------------------------------------------------------------

    op.execute("""
        CREATE UNLOGGED TABLE conversation_buffer (
            id BIGSERIAL PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            message JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute(
        "CREATE INDEX idx_conv_buffer_conv_id ON conversation_buffer(conversation_id)"
    )

    op.execute("""
        CREATE UNLOGGED TABLE conversation_meta (
            conversation_id TEXT PRIMARY KEY,
            contact_id TEXT,
            channel TEXT,
            email TEXT NOT NULL DEFAULT '',
            name TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    op.execute("""
        CREATE UNLOGGED TABLE kv_cache (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            expires_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute(
        "CREATE INDEX idx_kv_cache_expires ON kv_cache(expires_at) WHERE expires_at IS NOT NULL"
    )

    op.execute("""
        CREATE UNLOGGED TABLE webhook_dedup (
            event_id TEXT PRIMARY KEY,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL
        )
    """)
    op.execute(
        "CREATE INDEX idx_webhook_dedup_expires ON webhook_dedup(expires_at)"
    )

    op.execute("""
        CREATE UNLOGGED TABLE assist_notification (
            id BIGSERIAL PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute(
        "CREATE INDEX idx_assist_notif_conv ON assist_notification(conversation_id)"
    )

    # ------------------------------------------------------------------
    # Regular tables: use op.create_table() for cleaner autogenerate diff.
    # ------------------------------------------------------------------

    op.create_table(
        "langflow_correlation",
        sa.Column("correlation_id", sa.Text(), nullable=False),
        sa.Column("conversation_id", sa.Text(), nullable=False),
        sa.Column("contact_id", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("correlation_id"),
    )
    op.create_index(
        "idx_langflow_corr_expires", "langflow_correlation", ["expires_at"]
    )

    op.create_table(
        "langflow_result",
        sa.Column("correlation_id", sa.Text(), nullable=False),
        sa.Column("conversation_id", sa.Text(), nullable=True),
        sa.Column("contact_id", sa.Text(), nullable=True),
        sa.Column(
            "result",
            sa.dialects.postgresql.JSONB(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("correlation_id"),
    )
    op.create_index(
        "idx_langflow_result_expires", "langflow_result", ["expires_at"]
    )


def downgrade() -> None:
    """Drop all 7 Redis replacement tables."""
    op.drop_index("idx_langflow_result_expires", table_name="langflow_result")
    op.drop_table("langflow_result")

    op.drop_index("idx_langflow_corr_expires", table_name="langflow_correlation")
    op.drop_table("langflow_correlation")

    op.execute("DROP TABLE IF EXISTS assist_notification")
    op.execute("DROP TABLE IF EXISTS webhook_dedup")
    op.execute("DROP TABLE IF EXISTS kv_cache")
    op.execute("DROP TABLE IF EXISTS conversation_meta")
    op.execute("DROP TABLE IF EXISTS conversation_buffer")
