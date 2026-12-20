"""
auth.py — Sign in, sign up and "my account".

POST /api/auth/login            → { token, me }          (public)
POST /api/auth/register         → { token, me }          (public)
GET  /api/auth/me               → me                     (session required)
PUT  /api/auth/me               → update name / color
PUT  /api/auth/me/password      → set, change or remove the password
POST /api/auth/me/tutorials     → mark a tutorial as seen

`me` bundles everything the app needs about the session: the user, their
group, its members, and who shares data with whom.
"""

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException

import db.queries as q
from api.auth import create_token, hash_password, require_scope, verify_password
from api.models import (
    USERNAME_PATTERN, LoginRequest, PasswordChange, ProfileUpdate, RegisterRequest, TutorialSeen,
)
from db.scope import Scope

router = APIRouter()

BAD_LOGIN = "Usuario o contraseña incorrectos."
MIN_PASSWORD = 6

# Avatar colors for new members (the first one not used in the group is picked)
_PALETTE = ["#6366f1", "#ec4899", "#14b8a6", "#f59e0b", "#8b5cf6", "#0ea5e9", "#ef4444", "#84cc16"]


def new_invite_code() -> str:
    """8 characters, no look-alikes (0/O, 1/I) so it's easy to dictate or type."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


def build_me(user_id: str) -> dict:
    """Session payload: user + group + members + sharing, without any password hash."""
    user = q.auth_get_user(user_id)
    household = q.get_household(user["household_id"])
    members = q.get_household_members(user["household_id"])
    shares = q.get_household_shares(user["household_id"])
    is_admin = user.get("role") == "admin"

    me = next(m for m in members if m["id"] == user_id)
    return {
        "user": me,                                  # includes has_password
        "household": {
            "id": household["id"],
            "name": household["name"],
            # Only admins see / share the invite code
            "invite_code": household["invite_code"] if is_admin else None,
        },
        "members": [
            # has_password of OTHER members is only relevant to admins (to reset it)
            {**m, "has_password": m["has_password"] if (is_admin or m["id"] == user_id) else None}
            for m in members
        ],
        # Who can see whose data inside the group
        "shares": shares,
        "tutorials_seen": user.get("tutorials_seen") or [],
    }


def _session(user_id: str) -> dict:
    return {"token": create_token(user_id), "me": build_me(user_id)}


def _check_new_password(password: str | None) -> str | None:
    if not password:
        return None
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres.")
    return hash_password(password)


# ── Public ───────────────────────────────────────────────────────────────────

@router.post("/auth/login")
async def login(body: LoginRequest) -> dict:
    user = q.auth_find_user_by_username(body.username)
    if user is None or not user.get("household_id"):
        raise HTTPException(401, BAD_LOGIN)
    if user.get("password_hash"):
        if not body.password or not verify_password(body.password, user["password_hash"]):
            raise HTTPException(401, BAD_LOGIN)
    return _session(user["id"])


@router.post("/auth/register", status_code=201)
async def register(body: RegisterRequest) -> dict:
    username = body.username.strip().lower()
    if not re.match(USERNAME_PATTERN, username):
        raise HTTPException(422, "El usuario solo puede tener letras minúsculas, números, punto, "
                                 "guion o guion bajo (3 a 30 caracteres).")
    if q.username_taken(username):
        raise HTTPException(409, "Ese nombre de usuario ya está en uso. Prueba con otro.")
    password_hash = _check_new_password(body.password)
    name = body.name.strip()

    if body.invite_code:
        household = q.get_household_by_invite(body.invite_code)
        if household is None:
            raise HTTPException(404, "No encontramos un grupo con ese código de invitación. "
                                     "Revísalo con quien te invitó.")
        role = "member"
    else:
        household = q.create_household(
            (body.household_name or "").strip() or f"Finanzas de {name}", new_invite_code()
        )
        q.seed_household_categories(household["id"])
        role = "admin"

    used = {m.get("color") for m in q.get_household_members(household["id"])}
    color = next((c for c in _PALETTE if c not in used), _PALETTE[0])
    user = q.create_user(name, username, password_hash, household["id"], role, color)
    return _session(user["id"])


# ── Session required ─────────────────────────────────────────────────────────

@router.get("/auth/me")
async def me(scope: Scope = Depends(require_scope)) -> dict:
    return build_me(scope.user_id)


@router.put("/auth/me")
async def update_me(body: ProfileUpdate, scope: Scope = Depends(require_scope)) -> dict:
    fields = body.model_dump(exclude_none=True)
    if "name" in fields:
        fields["name"] = fields["name"].strip()
        fields["avatar"] = fields["name"][:1].upper()
    if fields:
        q.update_user(scope.user_id, **fields)
    return build_me(scope.user_id)


@router.put("/auth/me/password")
async def change_password(body: PasswordChange, scope: Scope = Depends(require_scope)) -> dict:
    user = q.auth_get_user(scope.user_id)
    if user.get("password_hash"):
        if not body.current_password or not verify_password(body.current_password, user["password_hash"]):
            raise HTTPException(403, "La contraseña actual no es correcta.")
    q.update_user(scope.user_id, password_hash=_check_new_password(body.new_password))
    return build_me(scope.user_id)


@router.post("/auth/me/tutorials")
async def tutorial_seen(body: TutorialSeen, scope: Scope = Depends(require_scope)) -> dict:
    seen = list(q.auth_get_user(scope.user_id).get("tutorials_seen") or [])
    if body.key not in seen:
        seen.append(body.key)
        q.update_user(scope.user_id, tutorials_seen=seen)
    return {"tutorials_seen": seen}
