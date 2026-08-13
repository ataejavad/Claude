"""Declarative base and the mixins every platform table is built from.

`TenantScopedMixin` deserves its own note. Principle 11 asks for multi-tenancy
to be considered at the data-model level from the start so it can be switched on
later without a rewrite — which is exactly what a `tenant_id` column costs
almost nothing to add now and is agonising to retrofit onto a populated
database. Full isolation (per-tenant policies, tenant-aware events, separate
resources) is deliberately *not* built yet; the column and its index are the
part that has to exist before there is data.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, MetaData, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON, TypeDecorator, Uuid

from gos.kernel.ids import uuid7

# Explicit naming so that Alembic emits stable, reviewable constraint names
# instead of database-generated ones that differ between environments.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_N_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class JsonB(TypeDecorator[dict[str, Any]]):
    """JSONB on PostgreSQL, plain JSON elsewhere.

    Standard 21 permits JSONB for flexible metadata — which the metadata engine
    genuinely needs — while SQLite has no JSONB, and the test suite has to run
    without a server. This keeps one column type across both.
    """

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class Base(DeclarativeBase):
    """Root of every ORM mapping."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    type_annotation_map = {  # noqa: RUF012
        dict[str, Any]: JsonB,
        uuid.UUID: Uuid(as_uuid=True),
        datetime: DateTime(timezone=True),
    }

    def __repr__(self) -> str:
        identifier = getattr(self, "id", None)
        return f"<{type(self).__name__} id={identifier}>"


class UuidPrimaryKeyMixin:
    """A time-ordered UUIDv7 primary key.

    Generated in the application rather than by the database so that an
    aggregate has its identity before it is persisted — the domain can record
    events referring to a new entity without a round trip to get its id.
    """

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)


class TimestampMixin:
    """Creation and modification instants, maintained by the database."""

    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class TenantScopedMixin:
    """Ownership of a row by a tenant.

    Nullable for now: the platform runs single-tenant, and rows created before
    tenancy is switched on belong to no tenant rather than to a fabricated one.
    Turning tenancy on means backfilling the column and tightening it to NOT
    NULL — a migration, not a redesign.
    """

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(default=None, index=True)


class AuditActorMixin:
    """Which actor created and last modified the row.

    Stored as the actor's string id rather than a foreign key to `users`,
    because an actor may be a service, a plugin or an AI agent that has no row
    in that table (see `kernel.context.Actor`).
    """

    created_by: Mapped[str | None] = mapped_column(String(128), default=None)
    updated_by: Mapped[str | None] = mapped_column(String(128), default=None)
