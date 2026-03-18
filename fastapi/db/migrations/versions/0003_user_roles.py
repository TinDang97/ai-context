"""Add user_roles table for RBAC.

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-18

Creates public.user_roles table with UUID primary key foreign-keyed to
auth.users (GoTrue managed). Uses raw op.execute() because the FK crosses
from public to auth schema — Alembic autogenerate cannot resolve auth.* tables.

The custom_access_token_hook function and its GRANTS are handled separately
in postgres/init-rbac.sql (infrastructure step, not schema migration).
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create user_roles table with FK to auth.users.

    NOTE: Run this migration AFTER GoTrue has started at least once and
    created the auth.users table. The FK will fail if auth.users does not exist.
    Sequence: docker-compose up supabase-auth → wait healthy → alembic upgrade head.
    """
    op.execute("""
        CREATE TABLE public.user_roles (
            user_id UUID PRIMARY KEY
                    REFERENCES auth.users(id) ON DELETE CASCADE,
            role    TEXT NOT NULL DEFAULT 'agent'
                    CHECK (role IN ('agent', 'manager', 'admin'))
        )
    """)


def downgrade() -> None:
    """Drop user_roles table."""
    op.execute("DROP TABLE IF EXISTS public.user_roles")
