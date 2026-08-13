"""Bridges `MessageSent` events to the WebSocket connection manager.

Registered as an ordinary `EventBus` subscriber (`module.py`), so it runs
after the sending transaction commits, exactly like every other subscriber —
real-time delivery gets ADR-0006's guarantee for free: nobody is pushed a
message that a database error then rolled back.
"""

from __future__ import annotations

from gos.kernel.events.base import DomainEvent
from gos.modules.messaging.domain.events import MessageSent
from gos.modules.messaging.infrastructure.realtime import ConnectionManager


class MessagePushHandler:
    def __init__(self, connections: ConnectionManager) -> None:
        self._connections = connections

    async def __call__(self, event: DomainEvent) -> None:
        if not isinstance(event, MessageSent):
            return

        payload = {
            "type": "message.sent",
            "message_id": str(event.message_id),
            "conversation_id": str(event.conversation_id),
            "sender_id": str(event.sender_id),
            "body": event.body,
            "sent_at": event.metadata.occurred_at.isoformat(),
        }
        for recipient_id in event.recipient_ids:
            await self._connections.send_to_user(recipient_id, payload)
