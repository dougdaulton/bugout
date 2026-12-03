"""FastAPI adapter: HTTP in, domain services, view models out."""

from .app import create_app

__all__ = ["create_app"]
