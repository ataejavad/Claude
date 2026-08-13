"""Use cases: one class per operation, each opening its own unit of work.

Every use case depends on `IdentityUnitOfWork` — an interface — never on a
SQLAlchemy repository class. The factory that builds the real one is supplied
by `infrastructure/module wiring`, which is the one place allowed to know both
the interface and its implementation (Standard 3, Standard 6).

Every use case follows the same shape — load or build aggregates, apply the
domain rule, track the aggregate, commit — because that shape is what makes
ADR-0006's guarantee hold everywhere: events publish only after the
transaction they describe has actually committed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import NoReturn
from uuid import UUID

from gos.kernel.events.bus import EventBus
from gos.modules.identity.application.contracts import (
    AccessTokenClaims,
    PasswordHasher,
    RefreshTokenStore,
    TokenPair,
    TokenService,
)
from gos.modules.identity.application.unit_of_work import IdentityUnitOfWork
from gos.modules.identity.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidTokenError,
    RoleNameConflictError,
    RoleNotFoundError,
    SlugAlreadyTakenError,
    TenantNotFoundError,
    TenantSuspendedError,
    UserDisabledError,
    UserNotFoundError,
)
from gos.modules.identity.domain.events import UserAuthenticated, UserAuthenticationFailed
from gos.modules.identity.domain.permissions import OWNER_PERMISSIONS
from gos.modules.identity.domain.role import Role
from gos.modules.identity.domain.tenant import Tenant
from gos.modules.identity.domain.user import User

UnitOfWorkFactory = Callable[[], IdentityUnitOfWork]


def _effective_permissions(user: User, roles: list[Role]) -> frozenset[str]:
    by_id = {role.id: role for role in roles}
    permissions: set[str] = set()
    for role_id in user.role_ids:
        role = by_id.get(role_id)
        if role is not None:
            permissions |= role.permissions
    return frozenset(permissions)


async def _load_roles(uow: IdentityUnitOfWork, user: User) -> list[Role]:
    return [role for role_id in user.role_ids if (role := await uow.roles.get(role_id))]


async def _issue_token_pair(
    token_service: TokenService,
    refresh_tokens: RefreshTokenStore,
    *,
    user: User,
    permissions: frozenset[str],
) -> TokenPair:
    access_token, access_expires_at = token_service.issue_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        permissions=permissions,
        display_name=user.display_name,
    )
    raw_refresh_token, refresh_record = await refresh_tokens.issue(
        user_id=user.id, tenant_id=user.tenant_id
    )
    return TokenPair(
        access_token=access_token,
        access_token_expires_at=access_expires_at,
        refresh_token=raw_refresh_token,
        refresh_token_expires_at=refresh_record.expires_at,
    )


@dataclass(frozen=True, slots=True)
class SignedUpTenant:
    tenant: Tenant
    owner: User
    tokens: TokenPair


class SignUpTenant:
    """Creates a tenant, its first user, and an 'owner' role with full
    identity permissions, all in one transaction — there is no moment where
    a tenant exists with nobody able to administer it."""

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        password_hasher: PasswordHasher,
        token_service: TokenService,
        refresh_tokens: RefreshTokenStore,
    ) -> None:
        self._uow_factory = uow_factory
        self._password_hasher = password_hasher
        self._token_service = token_service
        self._refresh_tokens = refresh_tokens

    async def execute(
        self, *, tenant_name: str, tenant_slug: str, email: str, password: str, display_name: str
    ) -> SignedUpTenant:
        async with self._uow_factory() as uow:
            if await uow.tenants.get_by_slug(tenant_slug) is not None:
                raise SlugAlreadyTakenError(f"Tenant slug '{tenant_slug}' is already taken.")

            tenant = Tenant.create(name=tenant_name, slug=tenant_slug)
            owner_role = Role.create(
                tenant_id=tenant.id, name="owner", permissions=OWNER_PERMISSIONS
            )
            owner = User.register(
                tenant_id=tenant.id,
                email=email,
                password_hash=self._password_hasher.hash(password),
                display_name=display_name,
            )
            owner.assign_role(owner_role.id)

            await uow.tenants.add(tenant)
            await uow.roles.add(owner_role)
            await uow.users.add(owner)
            uow.track(tenant)
            uow.track(owner_role)
            uow.track(owner)
            await uow.commit()

        # Issued after the transaction commits, not inside it: the refresh
        # token is written through its own session (`RefreshTokenStore` has
        # no reason to share this module's unit of work), so issuing it
        # earlier would insert a row whose `user_id` foreign key points at a
        # user that, from that session's perspective, does not exist yet.
        tokens = await _issue_token_pair(
            self._token_service,
            self._refresh_tokens,
            user=owner,
            permissions=owner_role.permissions,
        )
        return SignedUpTenant(tenant=tenant, owner=owner, tokens=tokens)


class AuthenticateUser:
    """Verifies credentials and issues a fresh token pair.

    Failure paths — unknown tenant, unknown email, wrong password, disabled
    user — all raise the same `InvalidCredentialsError` with the same message,
    so a caller cannot use response differences to enumerate registered
    emails. The specific reason still reaches the audit trail, just not the
    caller.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        event_bus: EventBus,
        password_hasher: PasswordHasher,
        token_service: TokenService,
        refresh_tokens: RefreshTokenStore,
    ) -> None:
        self._uow_factory = uow_factory
        self._event_bus = event_bus
        self._password_hasher = password_hasher
        self._token_service = token_service
        self._refresh_tokens = refresh_tokens

    async def execute(self, *, tenant_slug: str, email: str, password: str) -> TokenPair:
        async with self._uow_factory() as uow:
            tenant = await uow.tenants.get_by_slug(tenant_slug)
            if tenant is None:
                await self._reject(tenant_slug, email)

            user = await uow.users.get_by_email(tenant.id, email)
            if user is None or not self._password_hasher.verify(password, user.password_hash):
                await self._reject(tenant_slug, email)

            if not tenant.is_active:
                raise TenantSuspendedError("This tenant has been suspended.")
            if not user.is_active:
                raise UserDisabledError("This account has been disabled.")

            permissions = _effective_permissions(user, await _load_roles(uow, user))

            user.record_event(UserAuthenticated(user_id=user.id, tenant_id=tenant.id))
            uow.track(user)

            tokens = await _issue_token_pair(
                self._token_service,
                self._refresh_tokens,
                user=user,
                permissions=permissions,
            )
            await uow.commit()

        return tokens

    async def _reject(self, tenant_slug: str, email: str) -> NoReturn:
        # Not tied to a specific aggregate — this event has to publish even
        # though nothing was actually loaded successfully, so it is recorded
        # directly on the bus rather than through the unit-of-work's aggregate
        # tracking (which requires a real aggregate to hang the event off of).
        # `NoReturn` also lets mypy narrow `tenant`/`user` past the `is None`
        # checks at each call site instead of flagging them as still-optional.
        await self._event_bus.publish(
            UserAuthenticationFailed(tenant_slug=tenant_slug, email=email.strip().lower())
        )
        raise InvalidCredentialsError("Invalid email or password.")


class RefreshAccessToken:
    """Rotates a refresh token: the old one is revoked, a new pair issued.

    Rotation means a stolen refresh token is usable exactly once before the
    legitimate client's next refresh fails loudly — a simple, real signal of
    token theft that a long-lived static refresh token would not give.
    """

    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        token_service: TokenService,
        refresh_tokens: RefreshTokenStore,
    ) -> None:
        self._uow_factory = uow_factory
        self._token_service = token_service
        self._refresh_tokens = refresh_tokens

    async def execute(self, *, raw_refresh_token: str) -> TokenPair:
        record = await self._refresh_tokens.verify(raw_refresh_token)

        async with self._uow_factory() as uow:
            user = await uow.users.get(record.user_id)
            if user is None or not user.is_active:
                raise InvalidTokenError("This session is no longer valid.")

            permissions = _effective_permissions(user, await _load_roles(uow, user))

            await self._refresh_tokens.revoke(record.token_id)
            tokens = await _issue_token_pair(
                self._token_service,
                self._refresh_tokens,
                user=user,
                permissions=permissions,
            )
            await uow.commit()

        return tokens


class LogOut:
    def __init__(self, refresh_tokens: RefreshTokenStore) -> None:
        self._refresh_tokens = refresh_tokens

    async def execute(self, *, raw_refresh_token: str) -> None:
        record = await self._refresh_tokens.verify(raw_refresh_token)
        await self._refresh_tokens.revoke(record.token_id)


class InviteUser:
    """Creates a user in the caller's tenant. Requires `user.manage`,
    enforced by the route dependency — this use case trusts its caller."""

    def __init__(self, uow_factory: UnitOfWorkFactory, password_hasher: PasswordHasher) -> None:
        self._uow_factory = uow_factory
        self._password_hasher = password_hasher

    async def execute(
        self, *, tenant_id: UUID, email: str, password: str, display_name: str
    ) -> User:
        async with self._uow_factory() as uow:
            if await uow.tenants.get(tenant_id) is None:
                raise TenantNotFoundError(f"Tenant {tenant_id} does not exist.")
            if await uow.users.get_by_email(tenant_id, email) is not None:
                raise EmailAlreadyRegisteredError(
                    f"'{email}' is already registered in this tenant."
                )

            user = User.register(
                tenant_id=tenant_id,
                email=email,
                password_hash=self._password_hasher.hash(password),
                display_name=display_name,
            )
            await uow.users.add(user)
            uow.track(user)
            await uow.commit()

        return user


class CreateRole:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID, name: str, permissions: frozenset[str]) -> Role:
        async with self._uow_factory() as uow:
            if await uow.roles.get_by_name(tenant_id, name) is not None:
                raise RoleNameConflictError(f"Role '{name}' already exists in this tenant.")

            role = Role.create(tenant_id=tenant_id, name=name, permissions=permissions)
            await uow.roles.add(role)
            uow.track(role)
            await uow.commit()

        return role


class AssignRole:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID, user_id: UUID, role_id: UUID) -> None:
        async with self._uow_factory() as uow:
            user = await uow.users.get(user_id)
            if user is None or user.tenant_id != tenant_id:
                raise UserNotFoundError(f"User {user_id} does not exist in this tenant.")
            role = await uow.roles.get(role_id)
            if role is None or role.tenant_id != tenant_id:
                raise RoleNotFoundError(f"Role {role_id} does not exist in this tenant.")

            user.assign_role(role_id)
            await uow.users.add(user)
            uow.track(user)
            await uow.commit()


class ListUsers:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID) -> list[User]:
        async with self._uow_factory() as uow:
            return await uow.users.list_for_tenant(tenant_id)


class ListRoles:
    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow_factory = uow_factory

    async def execute(self, *, tenant_id: UUID) -> list[Role]:
        async with self._uow_factory() as uow:
            return await uow.roles.list_for_tenant(tenant_id)


__all__ = [
    "AccessTokenClaims",
    "AssignRole",
    "AuthenticateUser",
    "CreateRole",
    "InviteUser",
    "ListRoles",
    "ListUsers",
    "LogOut",
    "RefreshAccessToken",
    "SignUpTenant",
    "SignedUpTenant",
    "UnitOfWorkFactory",
]
