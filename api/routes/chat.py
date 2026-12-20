"""
chat.py — POST /api/chat endpoint.

Receives a plain-text message from the frontend, passes it through the
LangGraph agent, and returns the agent's text reply.

Privacy: the agent answers ONLY with the data of the view the person chose:
    view_user_id = None      → "Grupo": the person + everyone sharing with them
    view_user_id = <someone> → only that person (must be visible to the caller)
This isn't left to the prompt: the request Scope is narrowed before the agent
runs, so its tools (which go through db/queries.py) can't read anything else.
"""

import logging
from dataclasses import replace

from fastapi import APIRouter, HTTPException

import db.queries as q
from agent.graph import run_agent
from api.models import ChatRequest, ChatResponse
from db.scope import current_scope, set_scope

logger = logging.getLogger(__name__)

router = APIRouter()


def _audience(asker: dict, people: list[dict]) -> str:
    """Plain description of who's asking and whose data is in view (for the prompt)."""
    if len(people) == 1 and people[0]["id"] == asker["id"]:
        return f"You are talking to {asker['name']}, about their own finances only."
    if len(people) == 1:
        return (f"You are talking to {asker['name']}, who is looking at the finances of "
                f"{people[0]['name']} (shared with them).")
    names = ", ".join(p["name"] for p in people)
    return (f"You are talking to {asker['name']}. The view combines the finances of: {names}. "
            "When it helps, break amounts down per person.")


@router.post("/chat", response_model=ChatResponse, summary="Send a message to the financial advisor agent")
async def chat(request: ChatRequest) -> ChatResponse:
    """Run one conversation turn through the LangGraph agent, limited to the chosen view."""
    logger.info("POST /api/chat — message length: %d chars", len(request.message))

    scope = current_scope()
    if request.view_user_id:
        if not scope.can_see(request.view_user_id):
            raise HTTPException(403, "No tienes acceso a la información de esa persona.")
        scope = replace(scope, visible_user_ids=(request.view_user_id,))
        set_scope(scope)

    members = {m["id"]: m for m in q.get_users()}
    people = [members[uid] for uid in scope.visible_user_ids if uid in members]
    audience = _audience(members[scope.user_id], people)

    try:
        history = [m.model_dump() for m in request.history]
        reply = run_agent(request.message, history, audience)
    except Exception as exc:
        # Full traceback in the logs; the person sees a friendly message (api/errors.py)
        logger.exception("run_agent raised an unexpected error.")
        raise HTTPException(status_code=503, detail="El asesor no está disponible en este momento. "
                                                    "Inténtalo de nuevo en unos minutos.") from exc

    return ChatResponse(reply=reply)
