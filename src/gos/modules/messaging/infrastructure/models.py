"""ORM tables for the messaging module."""

from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gos.platform.db.base import Base, TimestampMixin, UuidPrimaryKeyMixin


class ConversationRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "messaging_conversations"
    __table_args__ = (Index("ix_messaging_conversations_tenant_id", "tenant_id"),)

    tenant_id: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[uuid.UUID]


class ConversationParticipantRecord(Base, TimestampMixin):
    """Join table: who is in a conversation.

    A real relation with a foreign key and an index, not a JSONB array on
    `ConversationRecord` — the same reasoning as identity's
    `identity_user_roles` (Standard 21). `created_at` doubles as "joined at".
    """

    __tablename__ = "messaging_conversation_participants"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messaging_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(index=True)


class MessageRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "messaging_messages"
    __table_args__ = (
        Index("ix_messaging_messages_conversation_created", "conversation_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messaging_conversations.id", ondelete="CASCADE")
    )
    sender_id: Mapped[uuid.UUID]
    body: Mapped[str] = mapped_column(Text)
