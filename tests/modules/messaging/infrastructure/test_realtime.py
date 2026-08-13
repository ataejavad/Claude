from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gos.kernel.ids import uuid7
from gos.modules.messaging.domain.events import MessageSent
from gos.modules.messaging.infrastructure.push_handler import MessagePushHandler
from gos.modules.messaging.infrastructure.realtime import ConnectionManager


@dataclass(eq=False)
class FakeSocket:
    """A `Sendable` that records what it was sent, and can be told to fail —
    for exercising the "one broken connection doesn't stop the rest" path."""

    sent: list[Any] = field(default_factory=list)
    fails: bool = False

    async def send_json(self, data: Any) -> None:
        if self.fails:
            raise RuntimeError("connection is gone")
        self.sent.append(data)


class TestConnectionManager:
    async def test_a_payload_reaches_every_connection_for_the_user(self) -> None:
        manager = ConnectionManager()
        user_id = uuid7()
        a, b = FakeSocket(), FakeSocket()
        manager.connect(user_id, a)
        manager.connect(user_id, b)

        await manager.send_to_user(user_id, {"hello": "world"})

        assert a.sent == [{"hello": "world"}]
        assert b.sent == [{"hello": "world"}]

    async def test_a_user_with_no_connection_is_not_an_error(self) -> None:
        await ConnectionManager().send_to_user(uuid7(), {"x": 1})

    async def test_a_disconnected_socket_receives_nothing(self) -> None:
        manager = ConnectionManager()
        user_id = uuid7()
        socket = FakeSocket()
        manager.connect(user_id, socket)

        manager.disconnect(user_id, socket)
        await manager.send_to_user(user_id, {"x": 1})

        assert socket.sent == []

    async def test_a_failing_connection_does_not_stop_delivery_to_others(self) -> None:
        manager = ConnectionManager()
        user_id = uuid7()
        broken, healthy = FakeSocket(fails=True), FakeSocket()
        manager.connect(user_id, broken)
        manager.connect(user_id, healthy)

        await manager.send_to_user(user_id, {"x": 1})

        assert healthy.sent == [{"x": 1}]

    def test_connection_count_reflects_open_sockets(self) -> None:
        manager = ConnectionManager()
        user_a, user_b = uuid7(), uuid7()
        manager.connect(user_a, FakeSocket())
        manager.connect(user_b, FakeSocket())

        assert manager.connection_count == 2

        manager.disconnect(user_a, next(iter(manager._connections[user_a])))
        assert manager.connection_count == 1


class TestMessagePushHandler:
    async def test_pushes_to_every_recipient_but_not_the_sender(self) -> None:
        manager = ConnectionManager()
        sender, recipient_a, recipient_b = uuid7(), uuid7(), uuid7()
        sockets = {u: FakeSocket() for u in (sender, recipient_a, recipient_b)}
        for user_id, socket in sockets.items():
            manager.connect(user_id, socket)

        handler = MessagePushHandler(manager)
        event = MessageSent(
            message_id=uuid7(),
            conversation_id=uuid7(),
            tenant_id=uuid7(),
            sender_id=sender,
            body="hello",
            recipient_ids=(recipient_a, recipient_b),
        )

        await handler(event)

        assert sockets[sender].sent == []
        assert sockets[recipient_a].sent[0]["body"] == "hello"
        assert sockets[recipient_b].sent[0]["body"] == "hello"

    async def test_a_recipient_with_no_open_connection_is_fine(self) -> None:
        handler = MessagePushHandler(ConnectionManager())
        event = MessageSent(
            message_id=uuid7(),
            conversation_id=uuid7(),
            tenant_id=uuid7(),
            sender_id=uuid7(),
            body="hello",
            recipient_ids=(uuid7(),),
        )

        await handler(event)  # must not raise
