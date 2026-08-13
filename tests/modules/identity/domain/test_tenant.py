from __future__ import annotations

import pytest

from gos.modules.identity.domain.events import TenantCreated
from gos.modules.identity.domain.tenant import Tenant, TenantStatus


class TestTenantCreate:
    def test_creates_an_active_tenant(self) -> None:
        tenant = Tenant.create(name="Acme Inc", slug="acme")

        assert tenant.name == "Acme Inc"
        assert tenant.slug == "acme"
        assert tenant.status is TenantStatus.ACTIVE
        assert tenant.is_active

    def test_records_a_tenant_created_event(self) -> None:
        tenant = Tenant.create(name="Acme Inc", slug="acme")

        events = tenant.pull_events()

        assert len(events) == 1
        assert isinstance(events[0], TenantCreated)
        assert events[0].slug == "acme"
        assert events[0].tenant_id == tenant.id

    def test_rejects_an_empty_name(self) -> None:
        with pytest.raises(ValueError, match="name"):
            Tenant.create(name="   ", slug="acme")

    @pytest.mark.parametrize(
        "slug",
        [
            "ab",  # too short
            "Acme",  # uppercase
            "-acme",  # starts with hyphen
            "acme-",  # ends with hyphen
            "acme_corp",  # underscore not allowed
            "a" * 65,  # too long
        ],
    )
    def test_rejects_malformed_slugs(self, slug: str) -> None:
        with pytest.raises(ValueError, match="slug"):
            Tenant.create(name="Acme Inc", slug=slug)

    def test_accepts_a_minimal_valid_slug(self) -> None:
        assert Tenant.create(name="A", slug="abc").slug == "abc"


class TestTenantLifecycle:
    def test_suspend_and_activate(self) -> None:
        tenant = Tenant.create(name="Acme Inc", slug="acme")

        tenant.suspend()
        assert not tenant.is_active
        assert tenant.status is TenantStatus.SUSPENDED

        tenant.activate()
        assert tenant.is_active
