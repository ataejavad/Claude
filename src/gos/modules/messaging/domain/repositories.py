"""Repository interfaces the application layer depends on."""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from uuid import UUID

from gos.modules.messaging.domain.conversation import Conversation
from gos.modules.messaging.domain.message import Message


@runtime_checkable
class ConversationRepository(Protocol):
    async def get(self, conversation_id: UUID) -> Conversation | None: ...

    async def find_direct(self, tenant_id: UUID, user_a: UUID, user_b: UUID) -> Conversation | None:
        """The existing direct conversation between these two users, if any —
        opening a DM with someone always resolves to the same thread."""
        ...

    async def list_for_participant(self, tenant_id: UUID, user_id: UUID) -> list[Conversation]: ...

    async def add(self, conversation: Conversation) -> None: ...


@runtime_checkable
class MessageRepository(Protocol):
    async def add(self, message: Message) -> None: ...

    async def list_for_conversation(
        self, conversation_id: UUID, *, before_id: UUID | None, limit: int
    ) -> list[Message]:
        """Up to `limit` messages older than `before_id` (or the newest
        `limit` when `before_id` is `None`), newest first — a message id is a
        stable, chronological cursor since ids are UUIDv7."""
        ...
