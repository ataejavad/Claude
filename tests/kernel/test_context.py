from __future__ import annotations

import asyncio

import pytest

from gos.kernel.context import (
    Actor,
    RequestContext,
    current_actor,
    current_context,
    current_tenant_id,
    require_context,
    use_context,
)
from gos.kernel.ids import uuid7


def make_context(**overrides: object) -> RequestContext:
    defaults: dict[str, object] = {
        "request_id": "req-1",
        "correlation_id": "corr-1",
        "actor": Actor(id="user-1", permissions=frozenset({"project.read"})),
    }
    defaults.update(overrides)
    return RequestContext(**defaults)  # type: ignore[arg-type]


def test_no_context_outside_a_scope() -> None:
    assert current_context() is None
    assert current_actor().is_system
    assert current_tenant_id() is None


def test_require_context_explains_the_mistake() -> None:
    with pytest.raises(RuntimeError, match="use_context"):
        require_context()


def test_context_is_restored_on_exit() -> None:
    outer = make_context(request_id="outer")

    with use_context(outer):
        assert require_context().request_id == "outer"
        with use_context(make_context(request_id="inner")):
            assert require_context().request_id == "inner"
        assert require_context().request_id == "outer"

    assert current_context() is None


def test_context_is_restored_even_when_the_body_raises() -> None:
    with pytest.raises(ValueError), use_context(make_context()):
        raise ValueError("boom")

    assert current_context() is None


def test_tenant_is_exposed_through_the_context() -> None:
    tenant_id = uuid7()

    with use_context(make_context(tenant_id=tenant_id)):
        assert current_tenant_id() == tenant_id


async def test_context_does_not_leak_between_concurrent_tasks() -> None:
    """Two requests in flight must not see each other's actor."""
    observed: dict[str, str] = {}

    async def handle(name: str) -> None:
        with use_context(make_context(request_id=name, actor=Actor(id=name))):
            await asyncio.sleep(0)  # force interleaving
            observed[name] = current_actor().id

    await asyncio.gather(handle("a"), handle("b"))

    assert observed == {"a": "a", "b": "b"}


class TestActorPermissions:
    def test_granted_permission_is_allowed(self) -> None:
        actor = Actor(id="u", permissions=frozenset({"project.read"}))
        assert actor.has_permission("project.read")

    def test_unlisted_permission_is_denied(self) -> None:
        actor = Actor(id="u", permissions=frozenset({"project.read"}))
        assert not actor.has_permission("project.delete")

    def test_admin_kind_grants_nothing_by_itself(self) -> None:
        """Authorization is per-permission; a role name is never a bypass."""
        admin = Actor(id="admin", kind="user", permissions=frozenset())
        assert not admin.has_permission("project.delete")

    def test_system_actor_bypasses_checks(self) -> None:
        assert Actor.system().has_permission("anything.at.all")


def test_background_context_acts_as_the_system() -> None:
    context = RequestContext.background()

    assert context.actor.is_system
    assert context.request_id == context.correlation_id
