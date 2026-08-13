"""The composition root.

This is the one place in the platform that is allowed to know both a contract
and its implementation. Everything else asks the container for a capability and
receives whatever this file bound — which is what makes `Cache`, `EventBus`,
`ObjectStorage` and the rest replaceable without touching business code
(Golden Rule 11).

Keeping it in a single file is deliberate: when the answer to "what actually
runs in production?" is spread across a dozen decorators, nobody can answer it.
"""

from __future__ import annotations

from gos.kernel.clock import Clock, SystemClock
from gos.kernel.config import Settings, get_settings
from gos.kernel.container import Container
from gos.kernel.events.bus import EventBus, InProcessEventBus
from gos.kernel.logging import configure_logging, get_logger
from gos.kernel.modules import Module, ModuleRegistry
from gos.modules.identity.module import IdentityModule
from gos.modules.messaging.module import MessagingModule
from gos.platform.db.session import Database
from gos.platform.observability.event_log import EventLogRecorder

logger = get_logger(__name__)


def build_container(settings: Settings | None = None) -> Container:
    """Wire the platform's capabilities to this deployment's implementations."""
    settings = settings or get_settings()
    container = Container()

    container.register(Settings, settings)
    container.register(Clock, SystemClock())

    event_bus = InProcessEventBus()
    container.register(EventBus, event_bus)

    database = Database(settings.database)
    database.connect()
    container.register(Database, database)

    # Journal every event that crosses the bus. Registered here rather than in a
    # module because auditability is a kernel guarantee, not a feature any
    # module can forget to opt into (Principle 9).
    event_bus.subscribe_all(EventLogRecorder(database))

    return container


def default_modules() -> list[Module]:
    """The modules this deployment runs.

    Each phase appends one entry here — the kernel itself never learns a
    module's internals, only its name and lifecycle.
    """
    return [IdentityModule(), MessagingModule()]


class Platform:
    """A configured, startable platform instance.

    Owns the container and the module registry, and sequences startup and
    shutdown around them. The API layer holds one of these; so does a worker
    process or a CLI command, which is why this does not live inside the
    FastAPI application factory.
    """

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        container: Container | None = None,
        modules: list[Module] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.container = container or build_container(self.settings)
        self.modules = ModuleRegistry()
        for module in modules if modules is not None else default_modules():
            self.modules.add(module)

    async def start(self) -> None:
        """Bind module capabilities, then start them in dependency order."""
        self.modules.register_all(self.container)
        await self.modules.start_all(self.container)
        logger.info(
            "platform_started",
            environment=self.settings.environment.value,
            module_count=len(self.modules.modules),
        )

    async def stop(self) -> None:
        """Stop modules, then release the kernel's own resources."""
        await self.modules.stop_all(self.container)

        database = self.container.try_resolve(Database)
        if database is not None:
            await database.disconnect()

        logger.info("platform_stopped")


def configure(settings: Settings | None = None) -> Settings:
    """Install logging and return the resolved settings. Call first, always."""
    settings = settings or get_settings()
    configure_logging(settings)
    return settings
