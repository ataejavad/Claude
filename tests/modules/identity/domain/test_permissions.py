from __future__ import annotations

import pytest

from gos.modules.identity.domain.permissions import OWNER_PERMISSIONS, is_well_formed_permission


class TestPermissionFormat:
    @pytest.mark.parametrize(
        "value",
        ["user.read", "project.create", "plugin_registry.install_v2", "a.b"],
    )
    def test_well_formed_permissions_are_accepted(self, value: str) -> None:
        assert is_well_formed_permission(value)

    @pytest.mark.parametrize(
        "value",
        [
            "user_manage",  # no dot
            "User.read",  # uppercase
            ".read",  # empty resource
            "user.",  # empty action
            "user..read",  # double dot
            "",
            "user.read.extra",  # more than one dot
        ],
    )
    def test_malformed_permissions_are_rejected(self, value: str) -> None:
        assert not is_well_formed_permission(value)

    def test_owner_permissions_are_all_well_formed(self) -> None:
        assert all(is_well_formed_permission(p) for p in OWNER_PERMISSIONS)
