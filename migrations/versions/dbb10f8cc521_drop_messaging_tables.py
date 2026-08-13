"""drop messaging tables

Revision ID: dbb10f8cc521
Revises: a30ca6c9ebda
Created: 2026-08-13 20:00:00.000000

Messaging is backed by a self-hosted Matrix homeserver now
(docs/adr/0009-replace-messaging-with-self-hosted-matrix.md) — Synapse owns
conversation and message data in its own database, so the GOS-owned tables
these created are no longer read or written by anything. Applied last in the
migration rollout, only once the Matrix-backed frontend is verified working,
so these tables remain a rollback safety net for the rest of the migration.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "dbb10f8cc521"
down_revision: str | None = "a30ca6c9ebda"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_messaging_messages_tenant_id", table_name="messaging_messages")
    op.drop_index("ix_messaging_messages_conversation_created", table_name="messaging_messages")
    op.drop_table("messaging_messages")
    op.drop_index(
        "ix_messaging_conversation_participants_tenant_id",
        table_name="messaging_conversation_participants",
    )
    op.drop_table("messaging_conversation_participants")
    op.drop_index("ix_messaging_conversations_tenant_id", table_name="messaging_conversations")
    op.drop_table("messaging_conversations")


def downgrade() -> None:
    op.create_table(
        "messaging_conversations",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messaging_conversations")),
    )
    op.create_index(
        "ix_messaging_conversations_tenant_id",
        "messaging_conversations",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "messaging_conversation_participants",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["messaging_conversations.id"],
            name=op.f(
                "fk_messaging_conversation_participants_conversation_id_messaging_conversations"
            ),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "conversation_id", "user_id", name=op.f("pk_messaging_conversation_participants")
        ),
    )
    op.create_index(
        op.f("ix_messaging_conversation_participants_tenant_id"),
        "messaging_conversation_participants",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "messaging_messages",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("sender_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["messaging_conversations.id"],
            name=op.f("fk_messaging_messages_conversation_id_messaging_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messaging_messages")),
    )
    op.create_index(
        "ix_messaging_messages_conversation_created",
        "messaging_messages",
        ["conversation_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_messaging_messages_tenant_id"), "messaging_messages", ["tenant_id"], unique=False
    )
