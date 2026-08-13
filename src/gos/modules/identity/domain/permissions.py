"""Permission strings.

Standard 27: permissions are granular (`project.read`, `plugin.install`), never
a role-name bypass like `if user.is_admin`. The kernel's `Actor.has_permission`
already enforces that shape of check; this module is only responsible for
validating the *strings* it lets into a role, and for naming the ones identity
itself understands.

Deliberately not a closed enum. A fixed catalog here would make this module
know the permission vocabulary of every module that will ever exist —
`messaging.send`, `workflow.approve`, permissions nobody has written yet. Any
`resource.action` string is accepted; an unknown one simply matches nobody,
which fails closed rather than failing to import.
"""

from __future__ import annotations

import re

_PERMISSION_PATTERN = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


def is_well_formed_permission(value: str) -> bool:
    """Whether `value` has the `resource.action` shape permissions require."""
    return bool(_PERMISSION_PATTERN.match(value))


# Permissions this module's own routes check. Other modules define their own
# constants the same way — there is no shared registry to keep in sync.
TENANT_MANAGE = "tenant.manage"
USER_READ = "user.read"
USER_MANAGE = "user.manage"
ROLE_MANAGE = "role.manage"
AUDIT_READ = "audit.read"

OWNER_PERMISSIONS: frozenset[str] = frozenset(
    {TENANT_MANAGE, USER_READ, USER_MANAGE, ROLE_MANAGE, AUDIT_READ}
)
"""Granted to the role created automatically for a tenant's first user.

Still just a permission set, not a bypass: the owner has these because their
role was granted them, and `has_permission` checks the set like it would for
anyone else (Standard 27) — there is no `is_owner` shortcut anywhere.
"""
