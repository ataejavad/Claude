"""ORM tables for the identity module.

Mapped by hand to and from the domain aggregates in `repositories.py` rather
than mapped directly onto the dataclasses — keeping SQLAlchemy out of
`domain/` entirely (Standard 5).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gos.platform.db.base import Base, TimestampMixin, UuidPrimaryKeyMixin


class TenantRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "identity_tenants"

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20))


class UserRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "identity_users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_identity_users_tenant_email"),
        Index("ix_identity_users_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_tenants.id", ondelete="CASCADE")
    )
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20))

    role_links: Mapped[list[UserRoleRecord]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )


class RoleRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "identity_roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_identity_roles_tenant_name"),
        Index("ix_identity_roles_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_tenants.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(100))
    permissions: Mapped[dict[str, Any]]
    """Stored as `{"permissions": [...]}` rather than a bare JSON array — the
    portable `JsonB` type is registered against `dict[str, Any]` (see
    `platform.db.base`), and a top-level array is a looser shape to validate
    and extend later (e.g. adding metadata alongside the list) than a keyed
    object is."""


class UserRoleRecord(Base, TimestampMixin):
    """Join table: which roles a user holds. A real relation, not a JSONB
    array on `UserRecord` — Standard 21 treats role assignment as core
    relational data, not flexible metadata, so it gets a foreign key and an
    index rather than an unconstrained list of ids."""

    __tablename__ = "identity_user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_roles.id", ondelete="CASCADE"), primary_key=True
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(index=True)

    user: Mapped[UserRecord] = relationship(back_populates="role_links")


class RefreshTokenRecord(Base, UuidPrimaryKeyMixin, TimestampMixin):
    """A refresh token's hash, never the token itself (Standard 28: a
    database backup or read replica must not hand out live sessions)."""

    __tablename__ = "identity_refresh_tokens"
    __table_args__ = (Index("ix_identity_refresh_tokens_user_id", "user_id"),)

    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("identity_users.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID]
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
