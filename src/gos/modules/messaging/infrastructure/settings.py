"""The messaging module's own configuration.

Kept out of the kernel's `Settings` deliberately, same reasoning as
identity's `IdentitySettings`: the kernel does not know this module exists.
"""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105


class MessagingSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GOS_MATRIX__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # Reached by the backend, server-to-server — the internal Synapse address.
    admin_base_url: str = "http://matrix-synapse:8008"
    # Handed to the browser in MatrixSessionResponse — what the frontend
    # points matrix-js-sdk at. Deliberately separate from admin_base_url:
    # the backend and the browser are not always on the same network path.
    public_base_url: str = "http://localhost:8008"
    server_name: str = "gos.local"

    registration_shared_secret: SecretStr = SecretStr(INSECURE_DEFAULT_SECRET)
    admin_access_token: SecretStr = SecretStr("")

    connect_timeout_seconds: float = Field(default=5.0, gt=0)
    read_timeout_seconds: float = Field(default=10.0, gt=0)

    @property
    def uses_insecure_default_secret(self) -> bool:
        return self.registration_shared_secret.get_secret_value() == INSECURE_DEFAULT_SECRET
