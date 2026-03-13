"""Migrate conversation_id, contact_id, chatwoot_contact_id from INTEGER to TEXT.

Revision ID: 0001
Revises: (initial migration)
Create Date: 2026-03-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Alter conversation_id, contact_id, chatwoot_contact_id from INTEGER to VARCHAR(255).

    The postgresql_using clause casts existing integer values to text so no data is lost.
    For SQLite (used in tests) the cast is not required — SQLite accepts the column
    redefinition via batch mode.
    """
    with op.batch_alter_table("failed_extractions") as batch_op:
        batch_op.alter_column(
            "conversation_id",
            existing_type=sa.Integer(),
            type_=sa.String(255),
            postgresql_using="conversation_id::text",
            existing_nullable=False,
        )
        batch_op.alter_column(
            "contact_id",
            existing_type=sa.Integer(),
            type_=sa.String(255),
            postgresql_using="contact_id::text",
            existing_nullable=False,
        )

    with op.batch_alter_table("customer_profiles") as batch_op:
        batch_op.alter_column(
            "chatwoot_contact_id",
            existing_type=sa.Integer(),
            type_=sa.String(255),
            postgresql_using="chatwoot_contact_id::text",
            existing_nullable=False,
        )


def downgrade() -> None:
    """Revert VARCHAR(255) back to INTEGER.

    The postgresql_using clause casts text back to integer.
    Rows with non-numeric string IDs will fail — downgrade is a destructive operation
    if UUID values have been stored.
    """
    with op.batch_alter_table("failed_extractions") as batch_op:
        batch_op.alter_column(
            "conversation_id",
            existing_type=sa.String(255),
            type_=sa.Integer(),
            postgresql_using="conversation_id::integer",
            existing_nullable=False,
        )
        batch_op.alter_column(
            "contact_id",
            existing_type=sa.String(255),
            type_=sa.Integer(),
            postgresql_using="contact_id::integer",
            existing_nullable=False,
        )

    with op.batch_alter_table("customer_profiles") as batch_op:
        batch_op.alter_column(
            "chatwoot_contact_id",
            existing_type=sa.String(255),
            type_=sa.Integer(),
            postgresql_using="chatwoot_contact_id::integer",
            existing_nullable=False,
        )
