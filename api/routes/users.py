"""users.py — The people whose data the current user can see.

GET /api/users → the user + every group member who shares their data with them.
Used for the "Yo / Grupo / cada persona" selector and for "¿de quién es este gasto?"
in forms. The full member list (including people who don't share) is in /api/auth/me.
"""

from fastapi import APIRouter

import db.queries as q
from db.scope import current_scope

router = APIRouter()


@router.get("/users")
async def list_users() -> list[dict]:
    scope = current_scope()
    members = q.get_users()
    # The current user first, then the rest by name
    visible = [m for m in members if scope.can_see(m["id"])]
    return sorted(visible, key=lambda m: (m["id"] != scope.user_id, m["name"].lower()))
