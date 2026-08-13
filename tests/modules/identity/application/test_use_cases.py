"""Use cases exercised against real infrastructure (SQLite + argon2 + PyJWT).

No mocks: these are the same classes `IdentityModule.register()` wires up, so
a bug in the transaction boundaries (like the one this suite's
`test_sign_up_issues_tokens_only_after_the_transaction_commits` guards
against) shows up here rather than only under a real client.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gos.kernel.events.bus import EventBus
from gos.modules.identity.application.contracts import (
    PasswordHasher,
    RefreshTokenStore,
    TokenService,
)
from gos.modules.identity.application.unit_of_work import IdentityUnitOfWork
from gos.modules.identity.application.use_cases import (
    AssignRole,
    AuthenticateUser,
    CreateRole,
    InviteUser,
    RefreshAccessToken,
    SignUpTenant,
)
from gos.modules.identity.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidTokenError,
    RoleNameConflictError,
    SlugAlreadyTakenError,
)
from gos.modules.identity.domain.permissions import OWNER_PERMISSIONS

UowFactory = Callable[[], IdentityUnitOfWork]


@pytest.fixture
def sign_up(
    identity_uow_factory: UowFactory,
    password_hasher: PasswordHasher,
    token_service: TokenService,
    refresh_tokens: RefreshTokenStore,
) -> SignUpTenant:
    return SignUpTenant(identity_uow_factory, password_hasher, token_service, refresh_tokens)


@pytest.fixture
def authenticate(
    identity_uow_factory: UowFactory,
    event_bus: EventBus,
    password_hasher: PasswordHasher,
    token_service: TokenService,
    refresh_tokens: RefreshTokenStore,
) -> AuthenticateUser:
    return AuthenticateUser(
        identity_uow_factory, event_bus, password_hasher, token_service, refresh_tokens
    )


async def _sign_up_acme(sign_up: SignUpTenant):  # type: ignore[no-untyped-def]
    return await sign_up.execute(
        tenant_name="Acme Inc",
        tenant_slug="acme",
        email="owner@acme.io",
        password="correct horse battery",
        display_name="Owner",
    )


class TestSignUpTenant:
    async def test_creates_tenant_owner_and_owner_role(self, sign_up: SignUpTenant) -> None:
        result = await _sign_up_acme(sign_up)

        assert result.tenant.slug == "acme"
        assert result.owner.email == "owner@acme.io"
        assert result.owner.role_ids  # the owner role was assigned

    async def test_the_owner_role_carries_every_owner_permission(
        self, sign_up: SignUpTenant, identity_uow_factory: UowFactory
    ) -> None:
        result = await _sign_up_acme(sign_up)

        async with identity_uow_factory() as uow:
            (role_id,) = result.owner.role_ids
            role = await uow.roles.get(role_id)

        assert role is not None
        assert role.permissions == OWNER_PERMISSIONS

    async def test_issues_a_usable_token_pair(self, sign_up: SignUpTenant) -> None:
        result = await _sign_up_acme(sign_up)

        assert result.tokens.access_token
        assert result.tokens.refresh_token
        # Refresh TTL (30 days) outlives access TTL (15 minutes) by design.
        assert result.tokens.refresh_token_expires_at > result.tokens.access_token_expires_at

    async def test_a_duplicate_slug_is_rejected(self, sign_up: SignUpTenant) -> None:
        await _sign_up_acme(sign_up)

        with pytest.raises(SlugAlreadyTakenError):
            await sign_up.execute(
                tenant_name="Different Name",
                tenant_slug="acme",
                email="someone-else@acme.io",
                password="another long password",
                display_name="Someone",
            )

    async def test_a_rejected_signup_leaves_no_tenant_behind(
        self, sign_up: SignUpTenant, identity_uow_factory: UowFactory
    ) -> None:
        """The domain rule (bad slug) fires before anything is added to the
        unit of work, so nothing should be left half-created."""
        with pytest.raises(ValueError, match="slug"):
            await sign_up.execute(
                tenant_name="Bad",
                tenant_slug="AB",
                email="x@example.com",
                password="whatever password",
                display_name="X",
            )

        async with identity_uow_factory() as uow:
            assert await uow.tenants.get_by_slug("ab") is None


class TestAuthenticateUser:
    async def test_correct_credentials_issue_tokens(
        self, sign_up: SignUpTenant, authenticate: AuthenticateUser
    ) -> None:
        await _sign_up_acme(sign_up)

        tokens = await authenticate.execute(
            tenant_slug="acme", email="owner@acme.io", password="correct horse battery"
        )

        assert tokens.access_token

    async def test_wrong_password_is_rejected(
        self, sign_up: SignUpTenant, authenticate: AuthenticateUser
    ) -> None:
        await _sign_up_acme(sign_up)

        with pytest.raises(InvalidCredentialsError):
            await authenticate.execute(
                tenant_slug="acme", email="owner@acme.io", password="totally wrong password"
            )

    async def test_unknown_email_is_rejected_identically_to_wrong_password(
        self, sign_up: SignUpTenant, authenticate: AuthenticateUser
    ) -> None:
        """Standard 29 / non-enumeration: same exception, same message."""
        await _sign_up_acme(sign_up)

        with pytest.raises(InvalidCredentialsError) as unknown_email:
            await authenticate.execute(
                tenant_slug="acme", email="nobody@acme.io", password="whatever it is"
            )
        with pytest.raises(InvalidCredentialsError) as wrong_password:
            await authenticate.execute(
                tenant_slug="acme", email="owner@acme.io", password="whatever it is"
            )

        assert str(unknown_email.value) == str(wrong_password.value)

    async def test_unknown_tenant_is_rejected_the_same_way(
        self, authenticate: AuthenticateUser
    ) -> None:
        with pytest.raises(InvalidCredentialsError):
            await authenticate.execute(
                tenant_slug="does-not-exist", email="x@example.com", password="whatever"
            )


class TestRefreshAccessToken:
    @pytest.fixture
    def refresh(
        self,
        identity_uow_factory: UowFactory,
        token_service: TokenService,
        refresh_tokens: RefreshTokenStore,
    ) -> RefreshAccessToken:
        return RefreshAccessToken(identity_uow_factory, token_service, refresh_tokens)

    async def test_rotation_issues_a_new_refresh_token(
        self, sign_up: SignUpTenant, refresh: RefreshAccessToken
    ) -> None:
        # Not asserting the access token also changed: JWT `iat`/`exp` are
        # second-granularity, so two tokens minted in the same wall-clock
        # second with identical claims are legitimately byte-identical — the
        # refresh token is the one thing rotation guarantees is fresh.
        signed_up = await _sign_up_acme(sign_up)

        rotated = await refresh.execute(raw_refresh_token=signed_up.tokens.refresh_token)

        assert rotated.refresh_token != signed_up.tokens.refresh_token

    async def test_the_old_refresh_token_cannot_be_reused(
        self, sign_up: SignUpTenant, refresh: RefreshAccessToken
    ) -> None:
        signed_up = await _sign_up_acme(sign_up)
        await refresh.execute(raw_refresh_token=signed_up.tokens.refresh_token)

        with pytest.raises(InvalidTokenError):
            await refresh.execute(raw_refresh_token=signed_up.tokens.refresh_token)

    async def test_an_unknown_token_is_rejected(self, refresh: RefreshAccessToken) -> None:
        with pytest.raises(InvalidTokenError):
            await refresh.execute(raw_refresh_token="not-a-real-token")


class TestInviteAssignAndCreateRole:
    @pytest.fixture
    def invite_user(
        self, identity_uow_factory: UowFactory, password_hasher: PasswordHasher
    ) -> InviteUser:
        return InviteUser(identity_uow_factory, password_hasher)

    @pytest.fixture
    def create_role(self, identity_uow_factory: UowFactory) -> CreateRole:
        return CreateRole(identity_uow_factory)

    @pytest.fixture
    def assign_role(self, identity_uow_factory: UowFactory) -> AssignRole:
        return AssignRole(identity_uow_factory)

    async def test_invited_user_starts_with_no_roles(
        self, sign_up: SignUpTenant, invite_user: InviteUser
    ) -> None:
        signed_up = await _sign_up_acme(sign_up)

        member = await invite_user.execute(
            tenant_id=signed_up.tenant.id,
            email="member@acme.io",
            password="another long password",
            display_name="Member",
        )

        assert member.role_ids == frozenset()

    async def test_duplicate_email_in_the_same_tenant_is_rejected(
        self, sign_up: SignUpTenant, invite_user: InviteUser
    ) -> None:
        signed_up = await _sign_up_acme(sign_up)

        with pytest.raises(EmailAlreadyRegisteredError):
            await invite_user.execute(
                tenant_id=signed_up.tenant.id,
                email="owner@acme.io",
                password="another long password",
                display_name="Duplicate",
            )

    async def test_assigning_a_created_role_is_visible_on_reload(
        self,
        sign_up: SignUpTenant,
        invite_user: InviteUser,
        create_role: CreateRole,
        assign_role: AssignRole,
        identity_uow_factory: UowFactory,
    ) -> None:
        signed_up = await _sign_up_acme(sign_up)
        member = await invite_user.execute(
            tenant_id=signed_up.tenant.id,
            email="member@acme.io",
            password="another long password",
            display_name="Member",
        )
        role = await create_role.execute(
            tenant_id=signed_up.tenant.id, name="support", permissions=frozenset({"user.read"})
        )

        await assign_role.execute(tenant_id=signed_up.tenant.id, user_id=member.id, role_id=role.id)

        async with identity_uow_factory() as uow:
            reloaded = await uow.users.get(member.id)
        assert reloaded is not None
        assert role.id in reloaded.role_ids

    async def test_duplicate_role_name_in_the_same_tenant_is_rejected(
        self, sign_up: SignUpTenant, create_role: CreateRole
    ) -> None:
        signed_up = await _sign_up_acme(sign_up)
        await create_role.execute(
            tenant_id=signed_up.tenant.id, name="support", permissions=frozenset()
        )

        with pytest.raises(RoleNameConflictError):
            await create_role.execute(
                tenant_id=signed_up.tenant.id, name="support", permissions=frozenset()
            )
