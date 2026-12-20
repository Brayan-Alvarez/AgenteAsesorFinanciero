"""
auth.py — Passwords, session tokens and the "who is calling?" dependency.

Flow:
    1. POST /api/auth/login → verify_password() → create_token(user)
    2. The browser stores the token and sends it on every request:
           Authorization: Bearer <token>
    3. require_scope() (attached to every protected router in main.py) decodes it,
       loads the user, computes who they can see, and sets the request Scope that
       db/queries.py uses to filter everything.

Passwords are optional per user (a user without password logs in with only
their username). When set, they're stored as PBKDF2-SHA256 hashes with a
random salt — never in plain text — using only the standard library.

Tokens are JWTs signed with HS256. The secret comes from AUTH_SECRET; if it's
not configured, it's derived from SUPABASE_SERVICE_KEY (already secret and
already set in every environment), so deploying this doesn't require a new
variable. Set AUTH_SECRET explicitly to rotate sessions independently.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import db.queries as q
from db.scope import Scope, set_scope

_PBKDF2_ITERATIONS = 310_000          # OWASP 2023 recommendation for PBKDF2-SHA256
_TOKEN_DAYS = 30
_ALGORITHM = "HS256"

SESSION_EXPIRED = "Tu sesión terminó. Vuelve a iniciar sesión."


# ── Passwords ────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """'mi clave' → 'pbkdf2_sha256$310000$<salt>$<hash>' (salt + hash in base64)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERATIONS)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iterations, salt_b64, hash_b64 = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), base64.b64decode(salt_b64), int(iterations)
        )
    except (ValueError, TypeError):
        return False
    # compare_digest takes the same time whether the first byte or the last differs
    return hmac.compare_digest(digest, base64.b64decode(hash_b64))


# ── Tokens ───────────────────────────────────────────────────────────────────

def _secret() -> str:
    explicit = os.getenv("AUTH_SECRET")
    if explicit:
        return explicit
    base = os.getenv("SUPABASE_SERVICE_KEY")
    if not base:
        raise RuntimeError("AUTH_SECRET (or SUPABASE_SERVICE_KEY) must be set to sign sessions.")
    return hashlib.sha256(f"finanzas-auth:{base}".encode()).hexdigest()


def create_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(days=_TOKEN_DAYS)}
    return jwt.encode(payload, _secret(), algorithm=_ALGORITHM)


def _decode(token: str) -> str:
    try:
        return jwt.decode(token, _secret(), algorithms=[_ALGORITHM])["sub"]
    except jwt.PyJWTError as exc:
        raise HTTPException(401, SESSION_EXPIRED) from exc


# ── FastAPI dependencies ─────────────────────────────────────────────────────

_bearer = HTTPBearer(auto_error=False)


def build_scope(user: dict) -> Scope:
    return Scope(
        user_id=user["id"],
        household_id=user["household_id"],
        role=user.get("role") or "member",
        visible_user_ids=tuple(q.auth_visible_user_ids(user["id"], user["household_id"])),
    )


async def require_scope(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> Scope:
    """Protects every data endpoint: no valid session → 401; otherwise sets the Scope."""
    if credentials is None:
        raise HTTPException(401, SESSION_EXPIRED)
    user = q.auth_get_user(_decode(credentials.credentials))
    if user is None or not user.get("household_id"):
        raise HTTPException(401, SESSION_EXPIRED)
    scope = build_scope(user)
    set_scope(scope)
    return scope


async def require_admin(scope: Scope = Depends(require_scope)) -> Scope:
    if not scope.is_admin:
        raise HTTPException(403, "Solo un administrador del grupo puede hacer esto.")
    return scope
