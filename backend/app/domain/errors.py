"""Domain errors.

Shaped like Sane's ``SaneError`` hierarchy (slug + HTTP status, message is
``str(exc)``, optional hint) so a Sane adapter can subclass or map them 1:1.
The domain never imports FastAPI; the API layer turns these into the
``{error, message, hint?, trace_id}`` envelope.
"""

from __future__ import annotations


class BugoutError(Exception):
    slug: str = "internal_error"
    status: int = 500

    def __init__(self, message: str = "", *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint


class NotAuthenticated(BugoutError):
    slug = "not_authenticated"
    status = 401


class NotFound(BugoutError):
    """Missing, or outside the caller's scope (absent, not 403)."""

    slug = "not_found"
    status = 404


class Forbidden(BugoutError):
    """The caller can see the resource but may not perform this action."""

    slug = "not_allowed"
    status = 403


class AdminRequired(BugoutError):
    slug = "admin_required"
    status = 403


class ValidationFailed(BugoutError):
    slug = "validation_error"
    status = 422


class UpstreamError(BugoutError):
    """A third-party feed (geocoder, map service) failed."""

    slug = "upstream_error"
    status = 502
