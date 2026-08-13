"""Journals every published domain event to `platform_event_log`.

Registered as a global observer on the event bus, so no publisher and no module
has to remember to record anything.

Two properties are load-bearing:

* **It cannot break a business operation.** The recorder runs after the
  publishing transaction has already committed, in its own session, and swallows
  its own failures. A full disk or a failed insert degrades the audit trail; it
  does not roll back work that succeeded.
* **It cannot duplicate.** `event_id` is unique, so a redelivered event — which
  a broker-backed bus will eventually produce — is silently ignored rather than
  journalled twice (Standard 24).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from gos.kernel.events.base import DomainEvent
from gos.kernel.logging import get_logger
from gos.platform.db.models import PlatformEventLog
from gos.platform.db.session import Database

logger = get_logger(__name__)

MAX_PAYLOAD_BYTES = 64 * 1024
"""Events are meant to be small (Standard 23). Anything past this is a design
smell, so the journal records that it happened and drops the oversized body
rather than letting one event bloat the table."""


class EventLogRecorder:
    """Writes an append-only journal entry for each published event."""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def __call__(self, event: DomainEvent) -> None:
        await self.record(event)

    async def record(self, event: DomainEvent) -> None:
        payload, error = _encode_payload(event)

        entry = PlatformEventLog(
            event_id=event.metadata.event_id,
            topic=event.topic,
            event_name=type(event).name,
            event_version=type(event).version,
            occurred_at=event.metadata.occurred_at,
            recorded_at=datetime.now(UTC),
            correlation_id=event.metadata.correlation_id,
            causation_id=event.metadata.causation_id,
            actor_id=event.metadata.actor_id,
            tenant_id=event.metadata.tenant_id,
            payload=payload,
            error=error,
        )

        try:
            async with self._database.session_scope() as session:
                session.add(entry)
                await session.commit()
        except IntegrityError:
            # The event was already journalled — a redelivery, not a fault.
            logger.debug(
                "event_log_duplicate_ignored",
                topic=event.topic,
                event_id=str(event.metadata.event_id),
            )
        except Exception as exc:
            # Deliberately broad. This runs after the business transaction has
            # already committed, so *any* failure here — a dead connection, a
            # disposed engine, a serialisation bug — must degrade the audit
            # trail rather than undo work that succeeded. It is logged at ERROR,
            # so it is contained but never silent (Standard 29).
            logger.error(
                "event_log_write_failed",
                topic=event.topic,
                event_id=str(event.metadata.event_id),
                error=str(exc),
                exc_info=exc,
            )


def _encode_payload(event: DomainEvent) -> tuple[dict[str, Any], str | None]:
    """Reduce the event's fields to something a JSON column will accept.

    Returns the payload and, if anything went wrong, a description of what —
    the journal never fails just because a field was unserialisable.
    """
    try:
        encoded = json.loads(json.dumps(event.payload(), default=_fallback))
    except (TypeError, ValueError) as exc:
        return {}, f"payload not serialisable: {exc}"

    if len(json.dumps(encoded)) > MAX_PAYLOAD_BYTES:
        return {}, f"payload exceeded {MAX_PAYLOAD_BYTES} bytes and was dropped"

    return encoded, None


def _fallback(value: object) -> str:
    if isinstance(value, UUID | datetime):
        return str(value)
    return repr(value)
