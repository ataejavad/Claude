"""Fixtures shared by every messaging test below this directory.

Overrides the root `platform` fixture to wire both `IdentityModule` and
`MessagingModule` — messaging's REST routes authenticate through identity's
`get_current_actor`, and its WebSocket route through identity's
`TokenService`, so both must be registered for `client` to exercise the real
request path.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gos.bootstrap import Platform
from gos.kernel.config import Settings
from gos.kernel.container import Container
from gos.kernel.events.bus import EventBus
from gos.modules.identity.module import IdentityModule
from gos.modules.messaging.application.unit_of_work import MessagingUnitOfWork
from gos.modules.messaging.infrastructure.unit_of_work import SqlAlchemyMessagingUnitOfWork
from gos.modules.messaging.module import MessagingModule
from gos.platform.db.session import Database


@pytest.fixture
def platform(settings: Settings, container: Container) -> Platform:
    return Platform(
        settings=settings, container=container, modules=[IdentityModule(), MessagingModule()]
    )


@pytest.fixture
def messaging_uow_factory(
    database: Database, event_bus: EventBus
) -> Callable[[], MessagingUnitOfWork]:
    def factory() -> MessagingUnitOfWork:
        return SqlAlchemyMessagingUnitOfWork(database, event_bus)

    return factory
