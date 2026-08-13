"""Kernel-owned tables.

Only tables the *kernel* owns belong here. A module's tables live in that
module's own infrastructure layer and are imported by `migrations/env.py`, so
that ownership of a table is never ambiguous (Standard 21).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from gos.platform.db.base import Base, TenantScopedMixin, UuidPrimaryKeyMixin


class PlatformEventLog(Base, UuidPrimaryKeyMixin, TenantScopedMixin):
    """An append-only record of every domain event the platform published.

    Principle 9 asks for auditability to be a platform capability rather than a
    per-feature afterthought. Since every meaningful state change already
    produces a domain event, journaling the bus gives that for free: what
    happened, when, on whose behalf, and under which request.

    Rows are written, never updated — there is deliberately no `updated_at` and
    no ORM path that modifies one. Restricting UPDATE and DELETE on this table
    to the migration role is the deployment's job; the schema only makes the
    intent unambiguous.
    """

    __tablename__ = "platform_event_log"

    event_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    """The id carried in the event envelope. Unique, so a redelivered event is
    rejected by the database rather than duplicated in the journal."""

    topic: Mapped[str] = mapped_column(String(200), index=True)
    event_name: Mapped[str] = mapped_column(String(160))
    event_version: Mapped[int]

    occurred_at: Mapped[datetime] = mapped_column(index=True)
    recorded_at: Mapped[datetime]

    correlation_id: Mapped[str | None] = mapped_column(String(64), index=True)
    causation_id: Mapped[str | None] = mapped_column(String(64))
    actor_id: Mapped[str | None] = mapped_column(String(128), index=True)

    payload: Mapped[dict[str, Any]]

    error: Mapped[str | None] = mapped_column(Text, default=None)
    """Set when the payload could not be serialised — the occurrence is still
    recorded, because losing the fact that an event happened is worse than
    losing its details."""

    __table_args__ = (Index("ix_platform_event_log_tenant_occurred", "tenant_id", "occurred_at"),)
