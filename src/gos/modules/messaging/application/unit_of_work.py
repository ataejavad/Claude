"""The messaging module's unit of work — same shape as identity's, for the
same reason: a use case reaches `uow.conversations` / `uow.messages` already
bound to the transaction's session, and constructs no repository itself."""

from __future__ import annotations

from types import TracebackType
from typing import Protocol, runtime_checkable

from gos.kernel.domain.entity import AggregateRoot
from gos.modules.messaging.domain.repositories import ConversationRepository, MessageRepository


@runtime_checkable
class MessagingUnitOfWork(Protocol):
    conversations: ConversationRepository
    messages: MessageRepository

    async def __aenter__(self) -> MessagingUnitOfWork: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...

    def track(self, aggregate: AggregateRoot) -> None: ...
