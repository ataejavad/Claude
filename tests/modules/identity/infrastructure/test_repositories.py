"""Repository round trips, including the parts most likely to silently break:
role-id diffing on `UserRepository.add`, and the flush ordering between three
aggregates that share no ORM `relationship()` (see `repositories.py`)."""

from __future__ import annotations

from gos.kernel.ids import uuid7
from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant
from gos.modules.identity.domain.user import User
from gos.modules.identity.infrastructure.repositories import (
    SqlAlchemyRoleRepository,
    SqlAlchemyTenantRepository,
    SqlAlchemyUserRepository,
)
from gos.platform.db.session import Database


async def test_tenant_round_trips(database: Database) -> None:
    tenant = Tenant.create(name="Acme Inc", slug="acme")

    async with database.session_scope() as session:
        await SqlAlchemyTenantRepository(session).add(tenant)
        await session.commit()

    async with database.session_scope() as session:
        loaded = await SqlAlchemyTenantRepository(session).get(tenant.id)

    assert loaded is not None
    assert loaded.name == "Acme Inc"
    assert loaded.slug == "acme"
    assert loaded.status == tenant.status


async def test_get_by_slug_finds_the_right_tenant(database: Database) -> None:
    async with database.session_scope() as session:
        repo = SqlAlchemyTenantRepository(session)
        await repo.add(Tenant.create(name="Acme", slug="acme"))
        await repo.add(Tenant.create(name="Other", slug="other"))
        await session.commit()

    async with database.session_scope() as session:
        found = await SqlAlchemyTenantRepository(session).get_by_slug("other")

    assert found is not None
    assert found.name == "Other"


async def test_get_by_slug_returns_none_when_absent(database: Database) -> None:
    async with database.session_scope() as session:
        assert await SqlAlchemyTenantRepository(session).get_by_slug("nope") is None


async def test_tenant_role_and_user_can_be_added_in_one_flush(database: Database) -> None:
    """Regression test: Tenant, Role and User share no `relationship()`, so
    nothing orders their inserts automatically — each repository's `add()`
    must flush its own row before a dependent FK is written."""
    tenant = Tenant.create(name="Acme Inc", slug="acme")
    role = Role.create(tenant_id=tenant.id, name="owner", permissions=frozenset({"user.read"}))
    user = User.register(
        tenant_id=tenant.id, email="owner@acme.io", password_hash="x", display_name="Owner"
    )
    user.assign_role(role.id)

    async with database.session_scope() as session:
        await SqlAlchemyTenantRepository(session).add(tenant)
        await SqlAlchemyRoleRepository(session).add(role)
        await SqlAlchemyUserRepository(session).add(user)
        await session.commit()  # must not raise a foreign key violation

    async with database.session_scope() as session:
        loaded = await SqlAlchemyUserRepository(session).get(user.id)

    assert loaded is not None
    assert loaded.role_ids == frozenset({role.id})


async def test_user_role_ids_round_trip(database: Database) -> None:
    tenant_id = uuid7()

    async with database.session_scope() as session:
        await SqlAlchemyTenantRepository(session).add(
            Tenant(id=tenant_id, name="Acme", slug="acme")
        )
        role_a = Role.create(tenant_id=tenant_id, name="a", permissions=frozenset())
        role_b = Role.create(tenant_id=tenant_id, name="b", permissions=frozenset())
        roles = SqlAlchemyRoleRepository(session)
        await roles.add(role_a)
        await roles.add(role_b)

        user = User.register(
            tenant_id=tenant_id, email="u@acme.io", password_hash="x", display_name="U"
        )
        user.assign_role(role_a.id)
        user.assign_role(role_b.id)
        await SqlAlchemyUserRepository(session).add(user)
        await session.commit()

    async with database.session_scope() as session:
        loaded = await SqlAlchemyUserRepository(session).get(user.id)
    assert loaded is not None
    assert loaded.role_ids == frozenset({role_a.id, role_b.id})

    # Revoke one role and persist again — the join-table diff must remove
    # exactly the revoked row and leave the other alone.
    assert loaded is not None
    loaded.revoke_role(role_a.id)
    async with database.session_scope() as session:
        await SqlAlchemyUserRepository(session).add(loaded)
        await session.commit()

    async with database.session_scope() as session:
        reloaded = await SqlAlchemyUserRepository(session).get(user.id)
    assert reloaded is not None
    assert reloaded.role_ids == frozenset({role_b.id})


async def test_get_by_email_is_case_and_tenant_scoped(database: Database) -> None:
    tenant_id = uuid7()
    other_tenant_id = uuid7()

    async with database.session_scope() as session:
        tenants = SqlAlchemyTenantRepository(session)
        await tenants.add(Tenant(id=tenant_id, name="A", slug="tenant-a"))
        await tenants.add(Tenant(id=other_tenant_id, name="B", slug="tenant-b"))

        users = SqlAlchemyUserRepository(session)
        await users.add(
            User.register(
                tenant_id=tenant_id, email="Person@Example.com", password_hash="x", display_name="P"
            )
        )
        await session.commit()

    async with database.session_scope() as session:
        users = SqlAlchemyUserRepository(session)
        found = await users.get_by_email(tenant_id, "person@example.com")
        wrong_tenant = await users.get_by_email(other_tenant_id, "person@example.com")

    assert found is not None
    assert wrong_tenant is None


async def test_list_for_tenant_only_returns_that_tenants_roles(database: Database) -> None:
    tenant_a, tenant_b = uuid7(), uuid7()

    async with database.session_scope() as session:
        roles = SqlAlchemyRoleRepository(session)
        await roles.add(Role.create(tenant_id=tenant_a, name="r1", permissions=frozenset()))
        await roles.add(Role.create(tenant_id=tenant_a, name="r2", permissions=frozenset()))
        await roles.add(Role.create(tenant_id=tenant_b, name="r3", permissions=frozenset()))
        await session.commit()

    async with database.session_scope() as session:
        result = await SqlAlchemyRoleRepository(session).list_for_tenant(tenant_a)

    assert {r.name for r in result} == {"r1", "r2"}
