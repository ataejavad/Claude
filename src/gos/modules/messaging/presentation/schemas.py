"""Response schema. There is only one endpoint left in this module — every
other messaging capability lives entirely between the frontend and Synapse."""

from __future__ import annotations

from pydantic import BaseModel


class MatrixSessionResponse(BaseModel):
    homeserver_url: str
    user_id: str
    access_token: str
    device_id: str
