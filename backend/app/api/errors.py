"""Sane's error envelope: ``{error, message, hint?, trace_id}`` for every failure.

Built with sane-core's ``error_response``, so ``message`` comes in the
request's language: a Bugout error's ``key`` names its text in
``app/locales`` (docs/TRANSLATIONS.md); an error without one keeps its English
text, or Sane's generic text for its slug in another language. Responses say
their language in ``Content-Language``.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sane_core.errors import error_response
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..domain.errors import BugoutError

log = logging.getLogger("bugout")

_HTTP_SLUGS = {
    400: "bad_request",
    401: "not_authenticated",
    403: "not_allowed",
    404: "not_found",
    405: "method_not_allowed",
    422: "validation_error",
}


def envelope(
    status: int,
    slug: str,
    message: str,
    hint: str | None = None,
    *,
    key: str | None = None,
    params: Mapping[str, object] | None = None,
) -> JSONResponse:
    return error_response(slug, message, status=status, hint=hint or None, key=key, params=params)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(BugoutError)
    async def _domain(_: Request, exc: BugoutError) -> JSONResponse:
        return envelope(
            exc.status, exc.slug, str(exc) or exc.slug, exc.hint, key=exc.key, params=exc.params
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        msg = first.get("msg", "Invalid request")
        return envelope(422, "validation_error", f"{where}: {msg}" if where else msg)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        slug = _HTTP_SLUGS.get(exc.status_code, "error")
        return envelope(exc.status_code, slug, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)
        return envelope(500, "internal_error", "Something went wrong on our side")
