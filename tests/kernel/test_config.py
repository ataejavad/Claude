from __future__ import annotations

import pytest
from pydantic import ValidationError as PydanticValidationError

from gos.kernel.config import DatabaseSettings, Environment, Settings, get_settings


def test_settings_are_immutable() -> None:
    """Configuration is read once at startup and never mutated at runtime."""
    settings = Settings(environment=Environment.TEST)

    with pytest.raises(PydanticValidationError):
        settings.app_name = "changed"  # type: ignore[misc]


def test_debug_is_rejected_in_production() -> None:
    with pytest.raises(PydanticValidationError, match="debug must be disabled"):
        Settings(environment=Environment.PRODUCTION, debug=True)


def test_database_url_is_a_secret() -> None:
    """The DSN carries a password, so it must not survive a stray repr()."""
    settings = DatabaseSettings(url="postgresql+asyncpg://user:hunter2@db:5432/gos")  # type: ignore[arg-type]

    assert "hunter2" not in repr(settings)
    assert "hunter2" not in str(settings.url)
    assert settings.dsn.endswith("@db:5432/gos")


def test_nested_settings_come_from_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOS_DATABASE__POOL_SIZE", "42")
    monkeypatch.setenv("GOS_ENVIRONMENT", "staging")

    settings = Settings()

    assert settings.database.pool_size == 42
    assert settings.environment is Environment.STAGING


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
