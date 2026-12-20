"""
main.py — FastAPI application entry point.

Architecture:
    /api/auth/*             → api/routes/auth.py       (public: login / register)
    every other /api/*      → requires a session (Authorization: Bearer <token>);
                              api/auth.require_scope sets who the caller is and what
                              they can see, and db/queries.py filters by it
    GET  /health            → inline health check

The legacy Google Sheets endpoints (api/routes/dashboard.py) are no longer
mounted: the app reads everything from Supabase, and those endpoints returned
the original household's Sheets data to anyone who called them.

CORS:
    Always allows the Vite dev server (http://localhost:5173).
    In production, set FRONTEND_URL to your Vercel URL so the deployed
    React app can reach this backend.

Running locally:
    uvicorn api.main:app --reload --port 8000

    Interactive API docs: http://localhost:8000/docs
"""

import logging
import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.auth import require_scope
from api.errors import register_error_handlers
from api.routes.auth import router as auth_router
from api.routes.household import router as household_router
from api.routes.chat import router as chat_router
from api.routes.categories import router as categories_router
from api.routes.budget import router as budget_router
from api.routes.transactions_db import router as transactions_db_router
from api.routes.debts import router as debts_router
from api.routes.users import router as users_router
from api.routes.summary import router as summary_router
from api.routes.subscriptions import router as subscriptions_router
from api.routes.recurring_expenses import router as recurring_expenses_router
from api.routes.income import router as income_router
from api.routes.primas import router as primas_router
from api.routes.imports import router as imports_router
from api.routes.savings import router as savings_router

# Load .env before anything else so that FRONTEND_ORIGIN and all other
# config variables are available when the app starts.
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Application instance
# ---------------------------------------------------------------------------

app = FastAPI(
    title="AgenteAsesorFinanciero API",
    description=(
        "REST API for the AI financial advisor agent. Every /api route except "
        "/api/auth/login and /api/auth/register requires a session token."
    ),
    version="1.0.0",
)

# ---------------------------------------------------------------------------
# Error handling — registered BEFORE CORS on purpose: Starlette wraps the app
# in middlewares in reverse order of registration, so CORS ends up outermost
# and its headers are added even to error responses.
# ---------------------------------------------------------------------------

register_error_handlers(app)

# ---------------------------------------------------------------------------
# CORS middleware
# ---------------------------------------------------------------------------

# Build the list of allowed origins.
# - Always allow the Vite dev server (React default port).
# - In production, set FRONTEND_URL to your Vercel deployment URL,
#   e.g. https://finanzas-belmont.vercel.app
_allowed_origins = ["http://localhost:5173"]

_frontend_url = os.getenv("FRONTEND_URL", "").strip()
if _frontend_url:
    _allowed_origins.append(_frontend_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,   # Required if the frontend ever sends cookies / auth headers.
    allow_methods=["*"],      # GET, POST, OPTIONS, etc.
    allow_headers=["*"],      # Content-Type, Authorization, etc.
)

logger.info("CORS enabled for origins: %s", _allowed_origins)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

# All routes are mounted under /api to make it easy to proxy them from
# the frontend dev server without ambiguity.

# Public: sign in / sign up (the /auth/me* endpoints inside check the session themselves)
app.include_router(auth_router, prefix="/api", tags=["auth"])

# Everything else requires a session. Declaring the dependency HERE, once per
# router, means a new endpoint can't accidentally be left unprotected.
_protected = [Depends(require_scope)]
for router, tag in [
    (household_router,          "household"),
    (chat_router,               "chat"),
    (categories_router,         "categories"),
    (budget_router,             "budget"),
    (transactions_db_router,    "transactions-db"),
    (debts_router,              "debts"),
    (users_router,              "users"),
    (summary_router,            "summary"),
    (subscriptions_router,      "subscriptions"),
    (recurring_expenses_router, "recurring-expenses"),
    (income_router,             "income"),
    (primas_router,             "primas"),
    (imports_router,            "imports"),
    (savings_router,            "savings"),
]:
    app.include_router(router, prefix="/api", tags=[tag], dependencies=_protected)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health", tags=["meta"], summary="Liveness probe")
async def health() -> dict:
    """Returns 200 OK when the server is up.  Used by deployment platforms."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Dev entry point — allows `python api/main.py` during quick testing
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
