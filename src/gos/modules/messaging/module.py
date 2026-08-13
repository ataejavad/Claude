"""Wires the messaging module's interfaces to their implementations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from gos.kernel.events.bus import EventBus
from gos.modules.messaging.application.unit_of_work import MessagingUnitOfWork
from gos.modules.messaging.application.use_cases import (
    AddParticipant,
    ListConversations,
    ListMessages,
    RemoveParticipant,
    SendMessage,
    StartDirectConversation,
    StartGroupConversation,
)
from gos.modules.messaging.domain.events import MessageSent
from gos.modules.messaging.infrastructure.push_handler import MessagePushHandler
from gos.modules.messaging.infrastructure.realtime import ConnectionManager
from gos.modules.messaging.infrastructure.unit_of_work import SqlAlchemyMessagingUnitOfWork
from gos.modules.messaging.presentation.router import router as messaging_router
from gos.platform.db.session import Database

if TYPE_CHECKING:
    from gos.kernel.container import Container


class MessagingModule:
    name = "messaging"
    # Not load-bearing at register()/start() time — every dependency on
    # identity's capabilities (TokenService, get_current_actor) is resolved
    # lazily, per-request, exactly like identity's own routes resolve their
    # use cases. Declared anyway because the dependency is real: this module
    # has nothing meaningful to authenticate a caller with on its own.
    depends_on: tuple[str, ...] = ("identity",)

    def register(self, container: Container) -> None:
        database = container.resolve(Database)
        event_bus = container.resolve(EventBus)

        def uow_factory() -> MessagingUnitOfWork:
            return SqlAlchemyMessagingUnitOfWork(database, event_bus)

        connections = ConnectionManager()
        container.register(ConnectionManager, connections)

        container.register(StartDirectConversation, StartDirectConversation(uow_factory))
        container.register(StartGroupConversation, StartGroupConversation(uow_factory))
        container.register(ListConversations, ListConversations(uow_factory))
        container.register(SendMessage, SendMessage(uow_factory))
        container.register(ListMessages, ListMessages(uow_factory))
        container.register(AddParticipant, AddParticipant(uow_factory))
        container.register(RemoveParticipant, RemoveParticipant(uow_factory))

        # Real-time push is an event-bus subscriber like any other — it runs
        # after the sending transaction commits, for free (ADR-0006).
        event_bus.subscribe(MessageSent, MessagePushHandler(connections))

    async def start(self, container: Container) -> None:
        pass

    async def stop(self, container: Container) -> None:
        pass

    def router(self) -> APIRouter | None:
        return messaging_router
