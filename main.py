"""Uvicorn entrypoint: uvicorn main:app --reload --host localhost --port 8001"""

from app.main import app

__all__ = ["app"]
