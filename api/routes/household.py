"""
household.py — Manage the group (pareja / familia).

Everyone:
  PUT    /api/household/shares                    "¿Quién puede ver mis datos?"
Admins only:
  PUT    /api/household                           rename the group
  POST   /api/household/invite-code               generate a new invite code
  PUT    /api/household/members/{id}/role         admin ↔ member
  POST   /api/household/members/{id}/reset-password   remove a member's password
  DELETE /api/household/members/{id}              remove a member and their data

Every response is the fresh `me` payload, so the UI just re-renders from it.
"""

from fastapi import APIRouter, Depends, HTTPException

import db.queries as q
from api.auth import require_admin, require_scope
from api.models import HouseholdUpdate, RoleUpdate, ShareUpdate
from api.routes.auth import build_me, new_invite_code
from db.scope import Scope

router = APIRouter()


def _member_of_group(scope: Scope, member_id: str) -> dict:
    member = next((m for m in q.get_household_members(scope.household_id) if m["id"] == member_id), None)
    if member is None:
        raise HTTPException(404, "Esa persona no hace parte de tu grupo.")
    return member


@router.put("/household/shares")
async def update_share(body: ShareUpdate, scope: Scope = Depends(require_scope)) -> dict:
    """Each person decides who can see THEIR data (owner is always the caller)."""
    if body.viewer_id == scope.user_id:
        raise HTTPException(422, "Siempre puedes ver tu propia información.")
    _member_of_group(scope, body.viewer_id)
    q.set_share(scope.user_id, body.viewer_id, body.allowed)
    return build_me(scope.user_id)


@router.put("/household")
async def rename_household(body: HouseholdUpdate, scope: Scope = Depends(require_admin)) -> dict:
    q.update_household(scope.household_id, name=body.name.strip())
    return build_me(scope.user_id)


@router.post("/household/invite-code")
async def regenerate_invite(scope: Scope = Depends(require_admin)) -> dict:
    """The previous code stops working (useful if it was shared by mistake)."""
    q.update_household(scope.household_id, invite_code=new_invite_code())
    return build_me(scope.user_id)


@router.put("/household/members/{member_id}/role")
async def change_role(member_id: str, body: RoleUpdate, scope: Scope = Depends(require_admin)) -> dict:
    _member_of_group(scope, member_id)
    if body.role == "member":
        admins = [m for m in q.get_household_members(scope.household_id) if m["role"] == "admin"]
        if len(admins) == 1 and admins[0]["id"] == member_id:
            raise HTTPException(422, "El grupo necesita al menos un administrador. "
                                     "Nombra a otra persona antes de quitar este rol.")
    q.update_user(member_id, role=body.role)
    return build_me(scope.user_id)


@router.post("/household/members/{member_id}/reset-password")
async def reset_password(member_id: str, scope: Scope = Depends(require_admin)) -> dict:
    """For a forgotten password: the member can sign in without one and create a new one."""
    if member_id == scope.user_id:
        raise HTTPException(422, "Para cambiar tu propia contraseña usa la sección Mi cuenta.")
    _member_of_group(scope, member_id)
    q.update_user(member_id, password_hash=None)
    return build_me(scope.user_id)


@router.delete("/household/members/{member_id}")
async def remove_member(member_id: str, scope: Scope = Depends(require_admin)) -> dict:
    if member_id == scope.user_id:
        raise HTTPException(422, "No puedes eliminarte a ti mismo del grupo.")
    _member_of_group(scope, member_id)
    q.delete_member(member_id)
    return build_me(scope.user_id)
