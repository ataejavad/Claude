"""Module contract and registry.

Principle 1 and Standard 8: each capability is an independent module with a
defined responsibility and lifecycle, communicating through APIs and events
rather than by reaching into another module's internals.

A module is the unit of assembly. It declares what it needs, binds what it
provides, subscribes to what it reacts to, and exposes one router. The kernel
composes modules; it never imports one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from gos.kernel.errors import ConfigurationError
from gos.kernel.logging import get_logger

if TYPE_CHECKING:
    from fastapi import APIRouter

    from gos.kernel.container import Container

logger = get_logger(__name__)


@runtime_checkable
class Module(Protocol):
    """A self-contained platform capability."""

    name: str
    """Stable identifier, e.g. ``identity``. Used in logs and dependency checks."""

    depends_on: tuple[str, ...]
    """Names of modules that must be registered before this one starts."""

    def register(self, container: Container) -> None:
        """Bind the capabilities this module provides.

        Called before any module starts, so a module may depend on another's
        bindings without depending on its startup order.
        """
        ...

    async def start(self, container: Container) -> None:
        """Acquire resources and subscribe to events. Called once, at startup."""
        ...

    async def stop(self, container: Container) -> None:
        """Release resources. Called once, at shutdown, in reverse order."""
        ...

    def router(self) -> APIRouter | None:
        """The module's HTTP surface, or ``None`` if it exposes none."""
        ...


class ModuleRegistry:
    """Holds the modules of a running platform and drives their lifecycle."""

    def __init__(self) -> None:
        self._modules: list[Module] = []
        self._started: list[Module] = []

    def add(self, module: Module) -> None:
        if any(m.name == module.name for m in self._modules):
            raise ConfigurationError(
                f"Module {module.name!r} is registered twice.",
                details={"module": module.name},
            )
        self._modules.append(module)

    @property
    def modules(self) -> tuple[Module, ...]:
        return tuple(self._modules)

    def _ordered(self) -> list[Module]:
        """Modules in dependency order.

        Resolved by repeated passes rather than a full topological sort: the
        module count is small, and this reports the actual cycle members when it
        cannot make progress, which is the part that matters when it fails.
        """
        by_name = {m.name: m for m in self._modules}

        for module in self._modules:
            missing = [d for d in module.depends_on if d not in by_name]
            if missing:
                raise ConfigurationError(
                    f"Module {module.name!r} depends on unregistered module(s): "
                    f"{', '.join(missing)}.",
                    details={"module": module.name, "missing": missing},
                )

        ordered: list[Module] = []
        placed: set[str] = set()
        remaining = list(self._modules)

        while remaining:
            progressed = [m for m in remaining if all(d in placed for d in m.depends_on)]
            if not progressed:
                cycle = sorted(m.name for m in remaining)
                raise ConfigurationError(
                    f"Circular module dependency among: {', '.join(cycle)}.",
                    details={"modules": cycle},
                )
            for module in progressed:
                ordered.append(module)
                placed.add(module.name)
            remaining = [m for m in remaining if m.name not in placed]

        return ordered

    def register_all(self, container: Container) -> None:
        """Let every module bind its capabilities."""
        for module in self._ordered():
            module.register(container)
            logger.debug("module_registered", module=module.name)

    async def start_all(self, container: Container) -> None:
        """Start every module in dependency order.

        If one fails, the modules already started are stopped again before the
        error propagates, so a failed startup does not leave half a platform
        holding connections.
        """
        for module in self._ordered():
            try:
                await module.start(container)
            except Exception:
                logger.error("module_start_failed", module=module.name, exc_info=True)
                await self.stop_all(container)
                raise
            self._started.append(module)
            logger.info("module_started", module=module.name)

    async def stop_all(self, container: Container) -> None:
        """Stop the started modules in reverse order, tolerating failures."""
        for module in reversed(self._started):
            try:
                await module.stop(container)
                logger.info("module_stopped", module=module.name)
            except Exception:
                # Shutdown is best-effort: one module's failure must not strand
                # the resources held by the modules behind it.
                logger.error("module_stop_failed", module=module.name, exc_info=True)
        self._started.clear()

    def routers(self) -> list[APIRouter]:
        """The routers of every module that exposes one, in dependency order."""
        return [r for m in self._ordered() if (r := m.router()) is not None]
