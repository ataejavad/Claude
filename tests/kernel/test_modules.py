from __future__ import annotations

import pytest
from fastapi import APIRouter

from gos.kernel.container import Container
from gos.kernel.errors import ConfigurationError
from gos.kernel.modules import ModuleRegistry


class RecordingModule:
    """A module that records its lifecycle calls into a shared log."""

    def __init__(
        self,
        name: str,
        log: list[str],
        *,
        depends_on: tuple[str, ...] = (),
        fail_on_start: bool = False,
        fail_on_stop: bool = False,
        has_router: bool = False,
    ) -> None:
        self.name = name
        self.depends_on = depends_on
        self._log = log
        self._fail_on_start = fail_on_start
        self._fail_on_stop = fail_on_stop
        self._router = APIRouter(prefix=f"/{name}") if has_router else None

    def register(self, container: Container) -> None:
        self._log.append(f"register:{self.name}")

    async def start(self, container: Container) -> None:
        if self._fail_on_start:
            raise RuntimeError(f"{self.name} refuses to start")
        self._log.append(f"start:{self.name}")

    async def stop(self, container: Container) -> None:
        if self._fail_on_stop:
            raise RuntimeError(f"{self.name} refuses to stop")
        self._log.append(f"stop:{self.name}")

    def router(self) -> APIRouter | None:
        return self._router


@pytest.fixture
def log() -> list[str]:
    return []


@pytest.fixture
def container() -> Container:
    return Container()


async def test_modules_start_in_dependency_order(log: list[str], container: Container) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("workflows", log, depends_on=("identity",)))
    registry.add(RecordingModule("identity", log))

    await registry.start_all(container)

    assert log == ["start:identity", "start:workflows"]


async def test_modules_stop_in_reverse_order(log: list[str], container: Container) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("identity", log))
    registry.add(RecordingModule("workflows", log, depends_on=("identity",)))

    await registry.start_all(container)
    log.clear()
    await registry.stop_all(container)

    assert log == ["stop:workflows", "stop:identity"]


async def test_a_failed_start_unwinds_what_already_started(
    log: list[str], container: Container
) -> None:
    """A half-started platform must not be left holding connections."""
    registry = ModuleRegistry()
    registry.add(RecordingModule("identity", log))
    registry.add(RecordingModule("broken", log, depends_on=("identity",), fail_on_start=True))

    with pytest.raises(RuntimeError, match="refuses to start"):
        await registry.start_all(container)

    assert log == ["start:identity", "stop:identity"]


async def test_a_failed_stop_does_not_strand_the_rest(log: list[str], container: Container) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("identity", log))
    registry.add(RecordingModule("stubborn", log, depends_on=("identity",), fail_on_stop=True))

    await registry.start_all(container)
    log.clear()
    await registry.stop_all(container)

    assert log == ["stop:identity"]


def test_duplicate_module_names_are_rejected(log: list[str]) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("identity", log))

    with pytest.raises(ConfigurationError, match="registered twice"):
        registry.add(RecordingModule("identity", log))


def test_missing_dependency_is_reported_by_name(log: list[str], container: Container) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("workflows", log, depends_on=("identity",)))

    with pytest.raises(ConfigurationError, match="identity"):
        registry.register_all(container)


def test_circular_dependencies_name_the_cycle(log: list[str], container: Container) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("a", log, depends_on=("b",)))
    registry.add(RecordingModule("b", log, depends_on=("a",)))

    with pytest.raises(ConfigurationError, match="Circular module dependency among: a, b"):
        registry.register_all(container)


def test_only_modules_with_a_router_contribute_one(log: list[str]) -> None:
    registry = ModuleRegistry()
    registry.add(RecordingModule("identity", log, has_router=True))
    registry.add(RecordingModule("silent", log))

    routers = registry.routers()

    assert len(routers) == 1
    assert routers[0].prefix == "/identity"
