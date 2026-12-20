"""
scope.py — "Who is asking, and what are they allowed to see?" for one request.

Every authenticated request sets a Scope (see api/auth.py). db/queries.py reads
it to filter EVERY query, so a person can never read or change data outside it:

    household_id      → the group (pareja / familia) the user belongs to
    visible_user_ids  → the user + every member who chose to share with them

Why a ContextVar instead of passing `scope` to every function? db/queries.py has
~80 functions and the agent tools call them too. Threading a parameter through
all of them is easy to forget once — and one forgotten filter is a data leak.
A ContextVar is per-request (each request runs in its own asyncio task with its
own copy of the context), and current_scope() FAILS CLOSED: if no scope was set,
the query raises instead of silently returning everybody's data.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Scope:
    user_id: str
    household_id: str
    role: str                          # "admin" | "member"
    visible_user_ids: tuple[str, ...]  # always includes user_id itself

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def can_see(self, user_id: str | None) -> bool:
        return user_id in self.visible_user_ids


class ScopeError(Exception):
    """Base class: the request tried to reach something outside its scope."""

    status_code = 403
    message = "No tienes acceso a esta información."


class NoScopeError(ScopeError):
    """A query ran without an authenticated user (programming error or no session)."""

    status_code = 401
    message = "Tu sesión terminó. Vuelve a iniciar sesión."


class NotFoundInScope(ScopeError):
    """The record doesn't exist — or exists but belongs to someone you can't see.
    Both cases answer the same on purpose, so nobody can probe for other people's ids."""

    status_code = 404
    message = "No encontramos lo que buscas. Es posible que se haya eliminado."


class NotAllowed(ScopeError):
    """The record is visible, but this action isn't allowed (e.g. not an admin)."""

    status_code = 403
    message = "No tienes permiso para hacer esto."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


_current: ContextVar[Scope | None] = ContextVar("current_scope", default=None)


def set_scope(scope: Scope | None) -> None:
    _current.set(scope)


def current_scope() -> Scope:
    scope = _current.get()
    if scope is None:
        raise NoScopeError()
    return scope
