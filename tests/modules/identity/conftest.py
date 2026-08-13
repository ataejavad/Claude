"""Fixtures shared by every identity test below this directory.

Overrides the root `platform` fixture so that `client` (defined once in the
root conftest) boots with `IdentityModule` registered — every identity API
test therefore exercises the real wiring in `IdentityModule.register()`, not a
hand-assembled substitute for it.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gos.bootstrap import Platform
from gos.kernel.config import Settings
from gos.kernel.container import Container
from gos.kernel.events.bus import EventBus
from gos.modules.identity.application.unit_of_work import IdentityUnitOfWork
from gos.modules.identity.infrastructure.jwt_token_service import JwtTokenService
from gos.modules.identity.infrastructure.password_hasher import Argon2PasswordHasher
from gos.modules.identity.infrastructure.refresh_token_store import SqlAlchemyRefreshTokenStore
from gos.modules.identity.infrastructure.settings import IdentitySettings
from gos.modules.identity.infrastructure.unit_of_work import SqlAlchemyIdentityUnitOfWork
from gos.modules.identity.module import IdentityModule
from gos.platform.db.session import Database


@pytest.fixture
def platform(settings: Settings, container: Container) -> Platform:
    return Platform(settings=settings, container=container, modules=[IdentityModule()])


@pytest.fixture
def identity_settings() -> IdentitySettings:
    return IdentitySettings()


@pytest.fixture
def password_hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher()


@pytest.fixture
def token_service(identity_settings: IdentitySettings) -> JwtTokenService:
    return JwtTokenService(identity_settings)


@pytest.fixture
def refresh_tokens(
    database: Database, identity_settings: IdentitySettings
) -> SqlAlchemyRefreshTokenStore:
    return SqlAlchemyRefreshTokenStore(database, identity_settings)


@pytest.fixture
def identity_uow_factory(
    database: Database, event_bus: EventBus
) -> Callable[[], IdentityUnitOfWork]:
    def factory() -> IdentityUnitOfWork:
        return SqlAlchemyIdentityUnitOfWork(database, event_bus)

    return factory
