"""The Conversation aggregate.

This is where "who may post here, and who gets notified" is decided — as a
membership check, not a permission check (see the module docstring). Every
operation that changes what a message reaches goes through this aggregate,
which is what lets `post_message` compute `MessageSent.recipient_ids` from
data it already has in hand rather than a second query.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.messaging.domain.errors import (
    CannotManageDirectConversationError,
    EmptyMessageError,
    InvalidGroupMembershipError,
    NotAParticipantError,
)
from gos.modules.messaging.domain.events import (
    DirectConversationStarted,
    GroupConversationCreated,
    MessageSent,
    ParticipantAdded,
    ParticipantRemoved,
)
from gos.modules.messaging.domain.message import Message

MAX_MESSAGE_LENGTH = 8_000


class ConversationKind(StrEnum):
    DIRECT = "direct"
    GROUP = "group"


@dataclass(eq=False, kw_only=True)
class Conversation(AggregateRoot):
    tenant_id: UUID
    created_by: UUID
    kind: ConversationKind = ConversationKind.DIRECT
    title: str = ""
    participant_ids: frozenset[UUID] = field(default_factory=frozenset)

    @classmethod
    def start_direct(cls, *, tenant_id: UUID, user_a: UUID, user_b: UUID) -> Conversation:
        if user_a == user_b:
            raise InvalidGroupMembershipError("A direct conversation needs two distinct users.")

        conversation = cls(
            tenant_id=tenant_id,
            kind=ConversationKind.DIRECT,
            created_by=user_a,
            participant_ids=frozenset({user_a, user_b}),
        )
        conversation.record_event(
            DirectConversationStarted(
                conversation_id=conversation.id,
                tenant_id=tenant_id,
                participant_ids=(user_a, user_b),
            )
        )
        return conversation

    @classmethod
    def start_group(
        cls, *, tenant_id: UUID, created_by: UUID, title: str, participant_ids: frozenset[UUID]
    ) -> Conversation:
        title = title.strip()
        if not title:
            raise InvalidGroupMembershipError("A group conversation requires a title.")

        members = participant_ids | {created_by}
        conversation = cls(
            tenant_id=tenant_id,
            kind=ConversationKind.GROUP,
            title=title,
            created_by=created_by,
            participant_ids=frozenset(members),
        )
        conversation.record_event(
            GroupConversationCreated(
                conversation_id=conversation.id,
                tenant_id=tenant_id,
                title=title,
                created_by=created_by,
                participant_ids=tuple(sorted(members, key=str)),
            )
        )
        return conversation

    @property
    def is_direct(self) -> bool:
        return self.kind is ConversationKind.DIRECT

    def add_participant(self, user_id: UUID) -> None:
        if self.is_direct:
            raise CannotManageDirectConversationError("Direct conversations have fixed membership.")
        if user_id in self.participant_ids:
            return
        self.participant_ids = self.participant_ids | {user_id}
        self.record_event(
            ParticipantAdded(conversation_id=self.id, tenant_id=self.tenant_id, user_id=user_id)
        )

    def remove_participant(self, user_id: UUID) -> None:
        if self.is_direct:
            raise CannotManageDirectConversationError("Direct conversations have fixed membership.")
        if user_id not in self.participant_ids:
            return
        self.participant_ids = self.participant_ids - {user_id}
        self.record_event(
            ParticipantRemoved(conversation_id=self.id, tenant_id=self.tenant_id, user_id=user_id)
        )

    def post_message(self, *, sender_id: UUID, body: str) -> Message:
        if sender_id not in self.participant_ids:
            raise NotAParticipantError("Only a participant may post in this conversation.")

        body = body.strip()
        if not body:
            raise EmptyMessageError("A message must not be empty.")
        if len(body) > MAX_MESSAGE_LENGTH:
            raise EmptyMessageError(f"A message must be at most {MAX_MESSAGE_LENGTH} characters.")

        message = Message(
            tenant_id=self.tenant_id, conversation_id=self.id, sender_id=sender_id, body=body
        )
        self.record_event(
            MessageSent(
                message_id=message.id,
                conversation_id=self.id,
                tenant_id=self.tenant_id,
                sender_id=sender_id,
                body=body,
                recipient_ids=tuple(self.participant_ids - {sender_id}),
            )
        )
        return message
