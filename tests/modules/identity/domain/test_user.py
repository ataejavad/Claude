from __future__ import annotations

import pytest

from gos.kernel.ids import uuid7
from gos.modules.identity.domain.events import RoleAssigned, RoleRevoked, UserDisabled, UserEnabled
from gos.modules.identity.domain.user import User


def _register(**overrides: object) -> User:
    defaults: dict[str, object] = {
        "tenant_id": uuid7(),
        "email": "Owner@Example.COM",
        "password_hash": "hashed",
        "display_name": "Owner",
    }
    defaults.update(overrides)
    return User.register(**defaults)  # type: ignore[arg-type]


class TestUserRegister:
    def test_normalises_the_email(self) -> None:
        assert _register().email == "owner@example.com"

    def test_defaults_display_name_to_email_when_blank(self) -> None:
        user = _register(display_name="  ")
        assert user.display_name == "owner@example.com"

    def test_starts_active_with_no_roles(self) -> None:
        user = _register()
        assert user.is_active
        assert user.role_ids == frozenset()

    def test_records_a_user_registered_event(self) -> None:
        user = _register()
        events = user.pull_events()
        assert len(events) == 1
        assert events[0].email == "owner@example.com"

    def test_rejects_an_address_without_at_sign(self) -> None:
        with pytest.raises(ValueError, match="email"):
            _register(email="not-an-email")

    def test_requires_a_password_hash(self) -> None:
        with pytest.raises(ValueError, match="password"):
            _register(password_hash="")


class TestUserLifecycle:
    def test_disable_then_enable(self) -> None:
        user = _register()
        user.pull_events()

        user.disable()
        assert not user.is_active
        assert isinstance(user.pull_events()[0], UserDisabled)

        user.enable()
        assert user.is_active
        assert isinstance(user.pull_events()[0], UserEnabled)

    def test_disabling_twice_is_a_no_op(self) -> None:
        user = _register()
        user.disable()
        user.pull_events()

        user.disable()

        assert user.pull_events() == []


class TestRoleAssignment:
    def test_assigning_a_role_records_an_event(self) -> None:
        user = _register()
        user.pull_events()
        role_id = uuid7()

        user.assign_role(role_id)

        assert role_id in user.role_ids
        events = user.pull_events()
        assert len(events) == 1
        assert isinstance(events[0], RoleAssigned)
        assert events[0].role_id == role_id

    def test_assigning_the_same_role_twice_is_a_no_op(self) -> None:
        user = _register()
        role_id = uuid7()
        user.assign_role(role_id)
        user.pull_events()

        user.assign_role(role_id)

        assert user.pull_events() == []
        assert user.role_ids == frozenset({role_id})

    def test_revoking_an_assigned_role_records_an_event(self) -> None:
        user = _register()
        role_id = uuid7()
        user.assign_role(role_id)
        user.pull_events()

        user.revoke_role(role_id)

        assert role_id not in user.role_ids
        assert isinstance(user.pull_events()[0], RoleRevoked)

    def test_revoking_an_unassigned_role_is_a_no_op(self) -> None:
        user = _register()
        user.pull_events()

        user.revoke_role(uuid7())

        assert user.pull_events() == []
