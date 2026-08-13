"""Domain events raised by the messaging module's aggregates.

`MessageSent` carries `recipient_ids` directly in its payload rather than
leaving a subscriber to re-derive "who should see this" by loading the
conversation. The `Conversation` aggregate already has the participant list in
hand when it posts the message (that is how it enforces membership in the
first place), so it costs nothing to include here — and it means the
real-time push handler in `infrastructure/realtime.py` needs no database
access at all, just the event.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

from gos.kernel.events.base import DomainEvent


@dataclass(frozen=True, kw_only=True)
class DirectConversationStarted(DomainEvent):
    name: ClassVar[str] = "messaging.direct_conversation_started"
    version: ClassVar[int] = 1

    conversation_id: UUID
    tenant_id: UUID
    participant_ids: tuple[UUID, ...]


@dataclass(frozen=True, kw_only=True)
class GroupConversationCreated(DomainEvent):
    name: ClassVar[str] = "messaging.group_conversation_created"
    version: ClassVar[int] = 1

    conversation_id: UUID
    tenant_id: UUID
    title: str
    created_by: UUID
    participant_ids: tuple[UUID, ...]


@dataclass(frozen=True, kw_only=True)
class ParticipantAdded(DomainEvent):
    name: ClassVar[str] = "messaging.participant_added"
    version: ClassVar[int] = 1

    conversation_id: UUID
    tenant_id: UUID
    user_id: UUID


@dataclass(frozen=True, kw_only=True)
class ParticipantRemoved(DomainEvent):
    name: ClassVar[str] = "messaging.participant_removed"
    version: ClassVar[int] = 1

    conversation_id: UUID
    tenant_id: UUID
    user_id: UUID


@dataclass(frozen=True, kw_only=True)
class MessageSent(DomainEvent):
    name: ClassVar[str] = "messaging.message_sent"
    version: ClassVar[int] = 1

    message_id: UUID
    conversation_id: UUID
    tenant_id: UUID
    sender_id: UUID
    body: str
    recipient_ids: tuple[UUID, ...]
    """Every other participant at the moment the message was sent — the
    real-time push fan-out list. Deliberately excludes the sender."""
