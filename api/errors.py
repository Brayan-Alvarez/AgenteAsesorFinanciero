"""
errors.py — One place that decides what an error looks like to the person using the app.

Rules:
  - Scope errors (db/scope.py) keep their status (401 / 403 / 404) and their
    friendly message — even when a route wrapped them in HTTPException(500).
  - Any 500 shows a generic, actionable message. Technical details (stack traces,
    database codes, table names) go to the server logs only, never to the screen.
  - Expected errors with a user-facing detail (4xx) pass through unchanged.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from db.scope import ScopeError

logger = logging.getLogger(__name__)

GENERIC_ERROR = "No pudimos completar la acción. Inténtalo de nuevo en unos minutos."

# A few routes still raise short English validation messages; show them in Spanish
_TRANSLATIONS = {
    "No fields to update.": "No hay cambios para guardar.",
    "No fields to update": "No hay cambios para guardar.",
    "Import not found.": "No encontramos ese extracto. Es posible que se haya eliminado.",
}


def _scope_response(exc: ScopeError) -> JSONResponse:
    return JSONResponse({"detail": exc.message}, status_code=exc.status_code)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ScopeError)
    async def scope_error(_request: Request, exc: ScopeError) -> JSONResponse:
        return _scope_response(exc)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # Routes often do `raise HTTPException(500, ...) from exc` — look at the cause
        if isinstance(exc.__cause__, ScopeError):
            return _scope_response(exc.__cause__)
        detail = exc.detail
        # 500 = "something broke": routes' own texts there are technical/English.
        # Other 5xx (e.g. 503 "el asesor no está disponible") are written for people.
        if exc.status_code == 500 and isinstance(detail, str):
            detail = GENERIC_ERROR
        elif isinstance(detail, str):
            detail = _TRANSLATIONS.get(detail, detail)
        return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=exc.headers)

    # Unexpected exceptions that no route caught. Implemented as a middleware (not
    # an exception_handler(Exception)) so the response still goes through CORS —
    # otherwise the browser would report a confusing CORS error instead of this one.
    @app.middleware("http")
    async def unexpected_errors(request: Request, call_next):
        try:
            return await call_next(request)
        except ScopeError as exc:
            return _scope_response(exc)
        except Exception:  # noqa: BLE001 — last line of defense, always logged
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            return JSONResponse({"detail": GENERIC_ERROR}, status_code=500)
