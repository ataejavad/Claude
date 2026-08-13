"""The identity module's own configuration.

Kept out of the kernel's `Settings` deliberately — the kernel does not know
this module exists (Principle 12), so its configuration is loaded
independently, with its own env prefix, and bound into the container by the
module itself during `register()`.
"""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105


class IdentitySettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GOS_AUTH__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    jwt_secret: SecretStr = SecretStr(INSECURE_DEFAULT_SECRET)
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = Field(default=900, gt=0)  # 15 minutes
    refresh_token_ttl_seconds: int = Field(default=60 * 60 * 24 * 30, gt=0)  # 30 days

    @property
    def uses_insecure_default_secret(self) -> bool:
        return self.jwt_secret.get_secret_value() == INSECURE_DEFAULT_SECRET
