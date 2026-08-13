"""The composition root binds what the platform promises."""

from __future__ import annotations

from gos.bootstrap import Platform
from gos.kernel.clock import Clock
from gos.kernel.config import Settings
from gos.kernel.container import Container
from gos.kernel.events.bus import EventBus
from gos.platform.db.session import Database


class TestWiring:
    def test_every_kernel_capability_is_bound(self, wired_container: Container) -> None:
        for capability in (Settings, Clock, EventBus, Database):
            assert wired_container.is_registered(capability), capability.__name__

    def test_capabilities_resolve_to_working_implementations(
        self, wired_container: Container
    ) -> None:
        assert wired_container.resolve(Clock).now().tzinfo is not None
        assert wired_container.resolve(Database).engine is not None

    async def test_the_event_journal_is_wired_without_a_module(
        self, wired_container: Container
    ) -> None:
        """Auditability is a kernel guarantee, so nothing has to opt into it."""
        bus = wired_container.resolve(EventBus)

        assert bus._global_handlers, "no global observer is journalling events"  # type: ignore[attr-defined]


class TestLifecycle:
    async def test_a_platform_with_no_modules_starts_and_stops(self, platform: Platform) -> None:
        await platform.start()
        await platform.stop()

    async def test_stopping_disposes_the_database(self, platform: Platform) -> None:
        await platform.start()
        await platform.stop()

        assert not await platform.container.resolve(Database).ping()
