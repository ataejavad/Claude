"""The one thing standing between a default secret and a forgeable token in
production is this check — it gets its own test rather than living only as a
manual step in a deployment checklist."""

from __future__ import annotations

import pytest

from gos.kernel.config import DatabaseSettings, Environment, Settings
from gos.kernel.container import Container
from gos.kernel.errors import ConfigurationError
from gos.kernel.events.bus import EventBus, InProcessEventBus
from gos.modules.identity.infrastructure.settings import INSECURE_DEFAULT_SECRET
from gos.modules.identity.module import IdentityModule
from gos.platform.db.session import Database


def _production_container() -> Container:
    settings = Settings(
        environment=Environment.PRODUCTION,
        database=DatabaseSettings(url="sqlite+aiosqlite:///:memory:"),
    )
    container = Container()
    container.register(Settings, settings)
    container.register(EventBus, InProcessEventBus())
    database = Database(settings.database)
    database.connect()
    container.register(Database, database)
    return container


def test_the_default_secret_is_refused_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOS_AUTH__JWT_SECRET", raising=False)

    with pytest.raises(ConfigurationError, match="JWT_SECRET"):
        IdentityModule().register(_production_container())


def test_an_explicit_secret_is_accepted_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOS_AUTH__JWT_SECRET", "a-real-production-secret-value")

    IdentityModule().register(_production_container())  # must not raise


def test_the_insecure_default_is_a_real_placeholder_string() -> None:
    """Guards against the constant itself being edited to something an
    operator could plausibly set on purpose, which would silently defeat the
    production check above."""
    assert "insecure" in INSECURE_DEFAULT_SECRET
