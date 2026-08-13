"""The concrete `MessagingUnitOfWork`: the kernel's unit of work, plus this
module's repositories bound to its session."""

from __future__ import annotations

from types import TracebackType

from gos.kernel.domain.entity import AggregateRoot
from gos.kernel.events.bus import EventBus
from gos.modules.messaging.domain.repositories import ConversationRepository, MessageRepository
from gos.modules.messaging.infrastructure.repositories import (
    SqlAlchemyConversationRepository,
    SqlAlchemyMessageRepository,
)
from gos.platform.db.session import Database, SqlAlchemyUnitOfWork


class SqlAlchemyMessagingUnitOfWork:
    """Satisfies `application.unit_of_work.MessagingUnitOfWork`."""

    conversations: ConversationRepository
    messages: MessageRepository

    def __init__(self, database: Database, event_bus: EventBus) -> None:
        self._inner = SqlAlchemyUnitOfWork(database, event_bus)

    async def __aenter__(self) -> SqlAlchemyMessagingUnitOfWork:
        await self._inner.__aenter__()
        self.conversations = SqlAlchemyConversationRepository(self._inner.session)
        self.messages = SqlAlchemyMessageRepository(self._inner.session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._inner.__aexit__(exc_type, exc, tb)

    async def commit(self) -> None:
        await self._inner.commit()

    async def rollback(self) -> None:
        await self._inner.rollback()

    def track(self, aggregate: AggregateRoot) -> None:
        self._inner.track(aggregate)
