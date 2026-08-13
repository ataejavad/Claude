"""SQLAlchemy implementations of the identity domain's repository interfaces.

Each repository translates explicitly between the ORM row and the domain
aggregate — no direct mapping of dataclasses onto tables — which is what keeps
`domain/` importable with no SQLAlchemy installed at all (Standard 5).

`add()` upserts rather than strictly inserting: use cases call it both to
create a new aggregate and to persist changes to one they loaded, and a single
merge-based method is simpler than separate create/update paths for aggregates
this small.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant, TenantStatus
from gos.modules.identity.domain.user import User, UserStatus
from gos.modules.identity.infrastructure.models import (
    RoleRecord,
    TenantRecord,
    UserRecord,
    UserRoleRecord,
)


class SqlAlchemyTenantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, tenant_id: UUID) -> Tenant | None:
        record = await self._session.get(TenantRecord, tenant_id)
        return _tenant_from_record(record) if record else None

    async def get_by_slug(self, slug: str) -> Tenant | None:
        result = await self._session.execute(select(TenantRecord).where(TenantRecord.slug == slug))
        record = result.scalar_one_or_none()
        return _tenant_from_record(record) if record else None

    async def add(self, tenant: Tenant) -> None:
        record = await self._session.get(TenantRecord, tenant.id)
        if record is None:
            record = TenantRecord(id=tenant.id)
            self._session.add(record)
        record.name = tenant.name
        record.slug = tenant.slug
        record.status = tenant.status.value

        # Tenant, Role and User are three separate aggregates with no ORM
        # `relationship()` between them (each references the others only by
        # id), so SQLAlchemy's flush has no dependency edge to order their
        # inserts by. Flushing here guarantees the tenant row physically
        # exists before a Role or User referencing it is ever inserted,
        # regardless of the order repositories are called in.
        await self._session.flush()


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID) -> User | None:
        record = await self._session.get(UserRecord, user_id)
        return _user_from_record(record) if record else None

    async def get_by_email(self, tenant_id: UUID, email: str) -> User | None:
        result = await self._session.execute(
            select(UserRecord).where(
                UserRecord.tenant_id == tenant_id,
                UserRecord.email == email.strip().lower(),
            )
        )
        record = result.scalar_one_or_none()
        return _user_from_record(record) if record else None

    async def list_for_tenant(self, tenant_id: UUID) -> list[User]:
        result = await self._session.execute(
            select(UserRecord)
            .where(UserRecord.tenant_id == tenant_id)
            .order_by(UserRecord.created_at)
        )
        return [_user_from_record(record) for record in result.scalars().all()]

    async def add(self, user: User) -> None:
        record = await self._session.get(UserRecord, user.id)
        if record is None:
            record = UserRecord(id=user.id, tenant_id=user.tenant_id)
            self._session.add(record)
        record.email = user.email
        record.password_hash = user.password_hash
        record.display_name = user.display_name
        record.status = user.status.value
        await self._session.flush()  # the row must exist before any role link does

        # Queried explicitly rather than read off `record.role_links`: that
        # relationship is eager-loaded (`lazy="selectin"`) on a *query* path
        # like `get()`, but this method just flushed the record itself, and
        # accessing the collection here risks an implicit lazy load — which
        # async SQLAlchemy cannot service outside an awaited call and raises
        # `MissingGreenlet` for. An explicit `select` has no such ambiguity.
        result = await self._session.execute(
            select(UserRoleRecord.role_id).where(UserRoleRecord.user_id == user.id)
        )
        existing_role_ids = set(result.scalars().all())

        for role_id in user.role_ids - existing_role_ids:
            self._session.add(
                UserRoleRecord(user_id=user.id, role_id=role_id, tenant_id=user.tenant_id)
            )

        removed_role_ids = existing_role_ids - user.role_ids
        if removed_role_ids:
            await self._session.execute(
                delete(UserRoleRecord).where(
                    UserRoleRecord.user_id == user.id,
                    UserRoleRecord.role_id.in_(removed_role_ids),
                )
            )


class SqlAlchemyRoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, role_id: UUID) -> Role | None:
        record = await self._session.get(RoleRecord, role_id)
        return _role_from_record(record) if record else None

    async def get_by_name(self, tenant_id: UUID, name: str) -> Role | None:
        result = await self._session.execute(
            select(RoleRecord).where(RoleRecord.tenant_id == tenant_id, RoleRecord.name == name)
        )
        record = result.scalar_one_or_none()
        return _role_from_record(record) if record else None

    async def list_for_tenant(self, tenant_id: UUID) -> list[Role]:
        result = await self._session.execute(
            select(RoleRecord)
            .where(RoleRecord.tenant_id == tenant_id)
            .order_by(RoleRecord.created_at)
        )
        return [_role_from_record(record) for record in result.scalars().all()]

    async def add(self, role: Role) -> None:
        record = await self._session.get(RoleRecord, role.id)
        if record is None:
            record = RoleRecord(id=role.id, tenant_id=role.tenant_id)
            self._session.add(record)
        record.name = role.name
        record.permissions = {"permissions": sorted(role.permissions)}

        # Same reasoning as `SqlAlchemyTenantRepository.add`: a User inserted
        # right after this Role, with a `role_ids` assignment, needs this
        # role's row to already exist for its `identity_user_roles` insert.
        await self._session.flush()


def _tenant_from_record(record: TenantRecord) -> Tenant:
    return Tenant(
        id=record.id,
        name=record.name,
        slug=record.slug,
        status=TenantStatus(record.status),
    )


def _user_from_record(record: UserRecord) -> User:
    return User(
        id=record.id,
        tenant_id=record.tenant_id,
        email=record.email,
        password_hash=record.password_hash,
        display_name=record.display_name,
        status=UserStatus(record.status),
        role_ids=frozenset(link.role_id for link in record.role_links),
    )


def _role_from_record(record: RoleRecord) -> Role:
    return Role(
        id=record.id,
        tenant_id=record.tenant_id,
        name=record.name,
        permissions=frozenset(record.permissions.get("permissions", [])),
    )
