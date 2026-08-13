"""Real-time delivery over WebSocket.

`ConnectionManager` holds live sockets in process memory, keyed by user id.
This is the one deliberately stateful piece of the whole platform — every
other kernel and module capability is stateless by design (Standard 16) — and
it is single-process by construction: two users connected to two different
instances of this API cannot reach each other. That is an accepted limit of
running one process, recorded in ADR-0008, and the reason `push` swallows a
failed send rather than raising: a socket going away mid-broadcast is normal
churn, not an error condition for the sender.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from gos.kernel.logging import get_logger

logger = get_logger(__name__)


@runtime_checkable
class Sendable(Protocol):
    """The one method this module needs from a WebSocket connection —
    narrowed from Starlette's `WebSocket` so this file has no FastAPI
    import and stays trivially testable with a fake."""

    async def send_json(self, data: Any) -> None: ...


class ConnectionManager:
    """Tracks each user's open sockets and fans a payload out to all of them."""

    def __init__(self) -> None:
        self._connections: dict[UUID, set[Sendable]] = defaultdict(set)

    def connect(self, user_id: UUID, connection: Sendable) -> None:
        self._connections[user_id].add(connection)
        logger.debug(
            "realtime_connected", user_id=str(user_id), connection_count=self.connection_count
        )

    def disconnect(self, user_id: UUID, connection: Sendable) -> None:
        connections = self._connections.get(user_id)
        if connections is None:
            return
        connections.discard(connection)
        if not connections:
            del self._connections[user_id]
        logger.debug(
            "realtime_disconnected", user_id=str(user_id), connection_count=self.connection_count
        )

    async def send_to_user(self, user_id: UUID, payload: dict[str, Any]) -> None:
        """Deliver `payload` to every open connection for `user_id`.

        Silent when the user has none — most recipients of a message are
        offline most of the time, and that is the ordinary case, not a
        failure to log.
        """
        for connection in list(self._connections.get(user_id, ())):
            try:
                await connection.send_json(payload)
            except Exception:
                # The connection is dead or dying; let the WebSocket route's
                # own disconnect handling remove it. Swallowed here so one
                # broken socket cannot stop delivery to the rest of the
                # recipient list (the same isolation principle as
                # `InProcessEventBus`).
                logger.debug("realtime_send_failed", user_id=str(user_id), exc_info=True)

    @property
    def connection_count(self) -> int:
        return sum(len(sockets) for sockets in self._connections.values())
