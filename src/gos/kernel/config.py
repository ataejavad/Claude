"""Platform configuration.

Configuration is never hard-coded (Standard 25). It is assembled from
environment variables and an optional `.env` file, validated once at startup,
and then treated as immutable. Secrets are typed as `SecretStr` so they cannot
be leaked by an accidental `repr()` in a log line (Standard 30).
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class DatabaseSettings(BaseSettings):
    """Connection settings for the primary relational store."""

    url: SecretStr = SecretStr("postgresql+asyncpg://gos:gos@localhost:5432/gos")
    pool_size: int = Field(default=10, ge=1, le=100)
    max_overflow: int = Field(default=5, ge=0, le=100)
    pool_timeout_seconds: float = Field(default=10.0, gt=0)
    command_timeout_seconds: float = Field(default=30.0, gt=0)
    echo: bool = False

    @property
    def dsn(self) -> str:
        return self.url.get_secret_value()


class ApiSettings(BaseSettings):
    """HTTP surface settings."""

    root_path: str = ""
    cors_origins: list[str] = Field(default_factory=list)
    request_timeout_seconds: float = Field(default=30.0, gt=0)
    docs_enabled: bool = True


class Settings(BaseSettings):
    """Root settings object. Read it through `get_settings()`."""

    model_config = SettingsConfigDict(
        env_prefix="GOS_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    app_name: str = "gos-kernel"
    environment: Environment = Environment.LOCAL
    debug: bool = False

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)

    @field_validator("debug")
    @classmethod
    def _no_debug_in_production(cls, value: bool, info) -> bool:  # type: ignore[no-untyped-def]
        if value and info.data.get("environment") is Environment.PRODUCTION:
            raise ValueError("debug must be disabled in production")
        return value

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, loading them on first access."""
    return Settings()


def reset_settings_cache() -> None:
    """Drop the cached settings. Only for tests and CLI tools."""
    get_settings.cache_clear()
