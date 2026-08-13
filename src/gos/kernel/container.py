"""The capability container.

Standard 10 requires dependencies to be injected rather than constructed inside
business services. This is the composition root that does the injecting: it maps
a contract (`Cache`, `EventBus`, `ObjectStorage`) to the implementation this
deployment happens to run, and hands it out on request.

It is intentionally small. A full IoC framework with autowiring and scopes would
be an abstraction adopted for its own sake (Standard 34); what the platform
actually needs is one place where "which implementation?" is answered, and a
loud failure when the answer is missing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from gos.kernel.errors import NotImplementedCapabilityError

T = TypeVar("T")

Factory = Callable[[], Any]


class Container:
    """Registry of capability implementations.

    Bindings come in two forms. A *singleton* is one shared instance — the right
    shape for connection pools, the event bus, and anything holding expensive
    state. A *factory* is called on every resolution, for things that must not
    be shared across requests.
    """

    def __init__(self) -> None:
        self._singletons: dict[type, Any] = {}
        self._factories: dict[type, Factory] = {}

    # -- registration -------------------------------------------------------

    def register(self, contract: type[T], instance: T) -> None:
        """Bind `contract` to a single shared `instance`."""
        self._singletons[contract] = instance
        self._factories.pop(contract, None)

    def register_factory(self, contract: type[T], factory: Callable[[], T]) -> None:
        """Bind `contract` to a `factory` invoked on every resolution."""
        self._factories[contract] = factory
        self._singletons.pop(contract, None)

    def register_lazy(self, contract: type[T], factory: Callable[[], T]) -> None:
        """Bind `contract` to a `factory` invoked once, on first resolution."""

        def build_once() -> T:
            instance = factory()
            self.register(contract, instance)
            return instance

        self._factories[contract] = build_once

    # -- resolution ---------------------------------------------------------

    def resolve(self, contract: type[T]) -> T:
        """The implementation bound to `contract`.

        Raises `NotImplementedCapabilityError` rather than returning ``None``:
        an unbound capability is a deployment misconfiguration, and it should
        fail where it is discovered, not as an `AttributeError` three frames
        later.
        """
        if contract in self._singletons:
            return self._singletons[contract]  # type: ignore[no-any-return]

        factory = self._factories.get(contract)
        if factory is not None:
            return factory()  # type: ignore[no-any-return]

        raise NotImplementedCapabilityError(
            f"No implementation is bound for capability {contract.__name__!r}.",
            details={"capability": contract.__name__},
        )

    def try_resolve(self, contract: type[T]) -> T | None:
        """The implementation bound to `contract`, or ``None`` if unbound."""
        try:
            return self.resolve(contract)
        except NotImplementedCapabilityError:
            return None

    def is_registered(self, contract: type) -> bool:
        return contract in self._singletons or contract in self._factories

    def clear(self) -> None:
        """Drop every binding. For tests and application shutdown."""
        self._singletons.clear()
        self._factories.clear()
