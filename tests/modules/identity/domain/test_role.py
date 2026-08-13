from __future__ import annotations

import pytest

from gos.kernel.ids import uuid7
from gos.modules.identity.domain.role import Role


class TestRoleCreate:
    def test_creates_a_role_with_its_permissions(self) -> None:
        role = Role.create(tenant_id=uuid7(), name="support", permissions=frozenset({"user.read"}))
        assert role.name == "support"
        assert role.permissions == frozenset({"user.read"})

    def test_records_a_role_created_event_with_sorted_permissions(self) -> None:
        role = Role.create(
            tenant_id=uuid7(),
            name="support",
            permissions=frozenset({"user.read", "audit.read"}),
        )
        event = role.pull_events()[0]
        assert event.permissions == ("audit.read", "user.read")

    def test_rejects_an_empty_name(self) -> None:
        with pytest.raises(ValueError, match="name"):
            Role.create(tenant_id=uuid7(), name="  ", permissions=frozenset())

    def test_rejects_malformed_permissions(self) -> None:
        with pytest.raises(ValueError, match="user_manage"):
            Role.create(tenant_id=uuid7(), name="broken", permissions=frozenset({"user_manage"}))

    def test_permits_an_empty_permission_set(self) -> None:
        role = Role.create(tenant_id=uuid7(), name="observer", permissions=frozenset())
        assert role.permissions == frozenset()
