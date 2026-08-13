"""Use cases: one class per operation, each opening its own unit of work.

Authorization here is the membership check baked into `Conversation` itself
(see the module docstring) — a use case's job is to load the right
conversation, confirm the actor belongs to it, and let the aggregate enforce
everything else.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from gos.modules.messaging.application.unit_of_work import MessagingUnitOfWork
from gos.modules.messaging.domain.conversation import Conversation
from gos.modules.messaging.domain.errors import ConversationNotFoundError
from gos.modules.messaging.domain.message import Message

UnitOfWorkFactory = Callable[[], MessagingUnitOfWork]


async def _get_as_participant(
    uow: MessagingUnitOfWork, *, tenant_id: UUID, conversation_id: UUID, actor_id: UUID
) -> Conversation:
    """The conversation, only if it exists, belongs to this tenant, and the
    actor is a participant — collapsed into one not-found error so a caller
    cannot distinguish "wrong id" from "not your conversation" (Standard 29,
    applied the same way the identity module applies it to logins)."""
    conversation = await uow.conversations.get(conversation_id)
    if (
        conversation is None
        or conversation.tenant_id != tenant_id
        or actor_id not in conversation.participant_ids
    ):
        raise ConversationNotFoundError(f"Conversation {conversation_id} was not found.")
    return conversation


class StartDirectConversation:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID, user_a: UUID, user_b: UUID) -> Conversation:
        async with self._uow_factory() as uow:
            existing = await uow.conversations.find_direct(tenant_id, user_a, user_b)
            if existing is not None:
                return existing

            conversation = Conversation.start_direct(
                tenant_id=tenant_id, user_a=user_a, user_b=user_b
            )
            await uow.conversations.add(conversation)
            uow.track(conversation)
            await uow.commit()

        return conversation


class StartGroupConversation:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(
        self, *, tenant_id: UUID, created_by: UUID, title: str, participant_ids: frozenset[UUID]
    ) -> Conversation:
        async with self._uow_factory() as uow:
            conversation = Conversation.start_group(
                tenant_id=tenant_id,
                created_by=created_by,
                title=title,
                participant_ids=participant_ids,
            )
            await uow.conversations.add(conversation)
            uow.track(conversation)
            await uow.commit()

        return conversation


class ListConversations:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID, user_id: UUID) -> list[Conversation]:
        async with self._uow_factory() as uow:
            return await uow.conversations.list_for_participant(tenant_id, user_id)


class SendMessage:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(
        self, *, tenant_id: UUID, conversation_id: UUID, sender_id: UUID, body: str
    ) -> Message:
        async with self._uow_factory() as uow:
            conversation = await _get_as_participant(
                uow, tenant_id=tenant_id, conversation_id=conversation_id, actor_id=sender_id
            )

            message = conversation.post_message(sender_id=sender_id, body=body)

            await uow.messages.add(message)
            uow.track(conversation)  # publishes MessageSent on commit
            await uow.commit()

        return message


class ListMessages:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(
        self,
        *,
        tenant_id: UUID,
        conversation_id: UUID,
        actor_id: UUID,
        before_id: UUID | None,
        limit: int,
    ) -> list[Message]:
        async with self._uow_factory() as uow:
            await _get_as_participant(
                uow, tenant_id=tenant_id, conversation_id=conversation_id, actor_id=actor_id
            )
            return await uow.messages.list_for_conversation(
                conversation_id, before_id=before_id, limit=limit
            )


class AddParticipant:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(
        self, *, tenant_id: UUID, conversation_id: UUID, actor_id: UUID, user_id: UUID
    ) -> None:
        async with self._uow_factory() as uow:
            conversation = await _get_as_participant(
                uow, tenant_id=tenant_id, conversation_id=conversation_id, actor_id=actor_id
            )
            conversation.add_participant(user_id)
            await uow.conversations.add(conversation)
            uow.track(conversation)
            await uow.commit()


class RemoveParticipant:
    """Any current participant may remove any other — self-service group
    membership, the same model as the chat products this mirrors. There is no
    'group owner' role to check against; if that turns out to be needed, it
    is a field on `Conversation`, not an identity permission — membership
    here is deliberately not RBAC (see the module docstring)."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(
        self, *, tenant_id: UUID, conversation_id: UUID, actor_id: UUID, user_id: UUID
    ) -> None:
        async with self._uow_factory() as uow:
            conversation = await _get_as_participant(
                uow, tenant_id=tenant_id, conversation_id=conversation_id, actor_id=actor_id
            )
            conversation.remove_participant(user_id)
            await uow.conversations.add(conversation)
            uow.track(conversation)
            await uow.commit()


__all__ = [
    "AddParticipant",
    "ListConversations",
    "ListMessages",
    "RemoveParticipant",
    "SendMessage",
    "StartDirectConversation",
    "StartGroupConversation",
    "UnitOfWorkFactory",
]
