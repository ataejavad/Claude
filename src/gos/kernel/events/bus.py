"""The event bus contract and its in-process implementation.

Principle 8 calls for a pluggable event bus. It deliberately does *not* call for
Kafka on day one: with a single deployable there is nothing to decouple across a
network, and a broker would add operational cost with no problem to solve
(Golden Rule 8). So the kernel defines the `EventBus` interface and ships an
in-process implementation; a broker-backed implementation of the same interface
can replace it later without any publisher or handler changing (Golden Rule 11).

The properties handlers must be able to rely on are established here rather than
in each implementation:

* **Isolation** — one failing handler never prevents the others from running,
  and never fails the publisher's transaction.
* **Idempotency** — handlers may be invoked more than once for the same event
  and must tolerate it (Standard 24). The in-process bus delivers at most once;
  a broker-backed one will deliver at least once, and code written against this
  contract must survive the stricter of the two.
* **Observability** — every dispatch is logged with the event topic, handler
  name and the correlation id inherited from the publishing request.
"""

from __future__ import annotations

import asyncio
import inspect
from collections import defaultdict
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol, TypeAlias, TypeVar, runtime_checkable

from gos.kernel.events.base import DomainEvent
from gos.kernel.logging import get_logger

logger = get_logger(__name__)

E = TypeVar("E", bound=DomainEvent)

EventHandler: TypeAlias = Callable[[DomainEvent], Awaitable[None] | None]
"""A subscriber. May be sync or async; the bus normalises the difference."""


@runtime_checkable
class EventBus(Protocol):
    """Publish/subscribe contract. Implementations are interchangeable."""

    def subscribe(self, event_type: type[DomainEvent], handler: EventHandler) -> None:
        """Register `handler` for every occurrence of `event_type`."""
        ...

    def subscribe_all(self, handler: EventHandler) -> None:
        """Register `handler` for every event, whatever its topic.

        For cross-cutting observers only — the event log, metrics, tracing. A
        business reaction must subscribe to the specific event it cares about,
        so that adding a new event type cannot silently change its behaviour.
        """
        ...

    async def publish(self, event: DomainEvent) -> None:
        """Deliver a single event to its subscribers."""
        ...

    async def publish_all(self, events: Sequence[DomainEvent]) -> None:
        """Deliver several events in order."""
        ...


class InProcessEventBus:
    """Dispatches events to in-memory handlers.

    Handlers are looked up by topic (``name.vN``) rather than by class, so a
    handler registered against one producer's event class also receives an
    identically-versioned event published by a different module — which is what
    makes producers replaceable.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []

    # -- registration -------------------------------------------------------

    def subscribe(self, event_type: type[DomainEvent], handler: EventHandler) -> None:
        topic = f"{event_type.name}.v{event_type.version}"
        self._handlers[topic].append(handler)
        logger.debug(
            "event_handler_subscribed",
            topic=topic,
            handler=_handler_name(handler),
        )

    def subscribe_all(self, handler: EventHandler) -> None:
        self._global_handlers.append(handler)
        logger.debug("event_observer_subscribed", handler=_handler_name(handler))

    def on(self, event_type: type[E]) -> Callable[[EventHandler], EventHandler]:
        """Decorator form of `subscribe`."""

        def decorator(handler: EventHandler) -> EventHandler:
            self.subscribe(event_type, handler)
            return handler

        return decorator

    def handlers_for(self, topic: str) -> tuple[EventHandler, ...]:
        """The handlers currently registered for `topic`. Introspection only."""
        return tuple(self._handlers.get(topic, ()))

    def clear(self) -> None:
        """Drop every subscription. For tests and hot-reload only."""
        self._handlers.clear()
        self._global_handlers.clear()

    # -- dispatch -----------------------------------------------------------

    async def publish(self, event: DomainEvent) -> None:
        handlers = [*self._handlers.get(event.topic, ()), *self._global_handlers]
        if not handlers:
            logger.debug("event_published_unhandled", topic=event.topic)
            return

        logger.info(
            "event_published",
            topic=event.topic,
            event_id=str(event.metadata.event_id),
            handler_count=len(handlers),
        )

        results = await asyncio.gather(
            *(self._invoke(handler, event) for handler in handlers),
            return_exceptions=True,
        )

        for handler, result in zip(handlers, results, strict=True):
            if isinstance(result, BaseException):
                # A subscriber's failure is its own. Surfacing it to the
                # publisher would couple them right back together, so it is
                # logged and contained.
                logger.error(
                    "event_handler_failed",
                    topic=event.topic,
                    event_id=str(event.metadata.event_id),
                    handler=_handler_name(handler),
                    error=str(result),
                    exc_info=result,
                )

    async def publish_all(self, events: Sequence[DomainEvent]) -> None:
        for event in events:
            await self.publish(event)

    @staticmethod
    async def _invoke(handler: EventHandler, event: DomainEvent) -> None:
        result = handler(event)
        if inspect.isawaitable(result):
            await result


def _handler_name(handler: EventHandler) -> str:
    return getattr(handler, "__qualname__", None) or repr(handler)
