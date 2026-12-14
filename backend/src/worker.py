"""Cloudflare Worker entrypoint for the FastAPI app."""

from workers import asgi

from app.main import app

Default = asgi.entrypoint(app)
