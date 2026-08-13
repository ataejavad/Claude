"""ASGI entry point.

uvicorn gos.main:app --reload
"""

from __future__ import annotations

from gos.api.app import create_app

app = create_app()
