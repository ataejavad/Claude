"""Wires the identity module's interfaces to their implementations and binds
its use cases into the container — the one file in this module allowed to
know both a contract and its implementation, mirroring `gos.bootstrap` at
module scope."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from gos.kernel.config import Environment, Settings
from gos.kernel.errors import ConfigurationError
from gos.kernel.events.bus import EventBus
from gos.kernel.logging import get_logger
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
    ListRoles,
    ListUsers,
    LogOut,
    RefreshAccessToken,
    SignUpTenant,
)
from gos.modules.identity.infrastructure.jwt_token_service import JwtTokenService
from gos.modules.identity.infrastructure.password_hasher import Argon2PasswordHasher
from gos.modules.identity.infrastructure.refresh_token_store import SqlAlchemyRefreshTokenStore
from gos.modules.identity.infrastructure.settings import IdentitySettings
from gos.modules.identity.infrastructure.unit_of_work import SqlAlchemyIdentityUnitOfWork
from gos.modules.identity.presentation.router import router as identity_router
from gos.platform.db.session import Database

if TYPE_CHECKING:
    from gos.kernel.container import Container

logger = get_logger(__name__)


class IdentityModule:
    name = "identity"
    depends_on: tuple[str, ...] = ()

    def register(self, container: Container) -> None:
        platform_settings = container.resolve(Settings)
        identity_settings = IdentitySettings()

        if (
            platform_settings.environment is Environment.PRODUCTION
            and identity_settings.uses_insecure_default_secret
        ):
            raise ConfigurationError(
                "GOS_AUTH__JWT_SECRET must be set in production — the default "
                "development secret would let anyone forge access tokens."
            )

        database = container.resolve(Database)
        event_bus = container.resolve(EventBus)

        password_hasher = Argon2PasswordHasher()
        token_service = JwtTokenService(identity_settings)
        refresh_tokens = SqlAlchemyRefreshTokenStore(database, identity_settings)

        def uow_factory() -> IdentityUnitOfWork:
            return SqlAlchemyIdentityUnitOfWork(database, event_bus)

        container.register(IdentitySettings, identity_settings)
        container.register(PasswordHasher, password_hasher)
        container.register(TokenService, token_service)
        container.register(RefreshTokenStore, refresh_tokens)

        container.register(
            SignUpTenant,
            SignUpTenant(uow_factory, password_hasher, token_service, refresh_tokens),
        )
        container.register(
            AuthenticateUser,
            AuthenticateUser(
                uow_factory, event_bus, password_hasher, token_service, refresh_tokens
            ),
        )
        container.register(
            RefreshAccessToken, RefreshAccessToken(uow_factory, token_service, refresh_tokens)
        )
        container.register(LogOut, LogOut(refresh_tokens))
        container.register(InviteUser, InviteUser(uow_factory, password_hasher))
        container.register(CreateRole, CreateRole(uow_factory))
        container.register(AssignRole, AssignRole(uow_factory))
        container.register(ListUsers, ListUsers(uow_factory))
        container.register(ListRoles, ListRoles(uow_factory))

        if identity_settings.uses_insecure_default_secret:
            logger.warning(
                "identity_using_insecure_default_jwt_secret",
                hint="set GOS_AUTH__JWT_SECRET before deploying",
            )

    async def start(self, container: Container) -> None:
        pass

    async def stop(self, container: Container) -> None:
        pass

    def router(self) -> APIRouter | None:
        return identity_router
