from __future__ import annotations

import pytest

from gos.kernel.container import Container
from gos.kernel.errors import NotImplementedCapabilityError


class Greeter:
    def greet(self) -> str:
        return "hello"


class LoudGreeter(Greeter):
    def greet(self) -> str:
        return "HELLO"


def test_resolves_the_registered_implementation() -> None:
    container = Container()
    container.register(Greeter, LoudGreeter())

    assert container.resolve(Greeter).greet() == "HELLO"


def test_unbound_capability_fails_loudly() -> None:
    """An unbound capability is a deployment fault, not a None to trip over later."""
    container = Container()

    with pytest.raises(NotImplementedCapabilityError) as excinfo:
        container.resolve(Greeter)

    assert excinfo.value.details["capability"] == "Greeter"


def test_try_resolve_returns_none_when_unbound() -> None:
    assert Container().try_resolve(Greeter) is None


def test_singletons_are_shared_and_factories_are_not() -> None:
    container = Container()
    container.register(Greeter, Greeter())
    assert container.resolve(Greeter) is container.resolve(Greeter)

    container.register_factory(Greeter, Greeter)
    assert container.resolve(Greeter) is not container.resolve(Greeter)


def test_lazy_binding_builds_once() -> None:
    calls = 0

    def build() -> Greeter:
        nonlocal calls
        calls += 1
        return Greeter()

    container = Container()
    container.register_lazy(Greeter, build)

    first = container.resolve(Greeter)
    second = container.resolve(Greeter)

    assert first is second
    assert calls == 1


def test_rebinding_replaces_the_previous_binding() -> None:
    container = Container()
    container.register_factory(Greeter, Greeter)
    container.register(Greeter, LoudGreeter())

    assert container.resolve(Greeter).greet() == "HELLO"
