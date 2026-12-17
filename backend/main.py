"""Uvicorn ASGI entrypoint for SupportMind."""

from backend.api import create_app

app = create_app()
