"""
test_auth.py — Sessions, passwords and "every data endpoint is protected".

No database: the few queries auth needs are replaced with in-memory fakes.
"""

import pytest
from fastapi.testclient import TestClient

import db.queries as q
from api.auth import create_token, hash_password, verify_password
from api.main import app
from db.scope import NotFoundInScope, current_scope

USERS = {
    "u-belmont": {"id": "u-belmont", "household_id": "hh-1", "role": "admin",
                  "username": "belmont", "password_hash": None},
    "u-sofi":    {"id": "u-sofi", "household_id": "hh-1", "role": "member",
                  "username": "sofi", "password_hash": hash_password("secreta123")},
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-secret")
    monkeypatch.setattr(q, "auth_get_user", lambda uid: USERS.get(uid))
    monkeypatch.setattr(q, "auth_find_user_by_username",
                        lambda name: next((u for u in USERS.values() if u["username"] == name), None))
    # Sofi shares with Belmont; Belmont doesn't share with Sofi
    monkeypatch.setattr(q, "auth_visible_user_ids",
                        lambda uid, _hh: ["u-belmont", "u-sofi"] if uid == "u-belmont" else [uid])
    return TestClient(app)


def _auth(user_id: str) -> dict:
    return {"Authorization": f"Bearer {create_token(user_id)}"}


# ── Passwords ────────────────────────────────────────────────────────────────

def test_password_hash_roundtrip() -> None:
    stored = hash_password("mi clave")
    assert stored.startswith("pbkdf2_sha256$")
    assert "mi clave" not in stored
    assert verify_password("mi clave", stored)
    assert not verify_password("otra", stored)


def test_same_password_gets_different_hashes() -> None:
    assert hash_password("x" * 8) != hash_password("x" * 8)   # random salt


# ── Every data endpoint requires a session ───────────────────────────────────

PUBLIC = {"/api/auth/login", "/api/auth/register"}


def _protected_routes():
    for route in app.routes:
        if route.path.startswith("/api") and route.path not in PUBLIC:
            for method in route.methods - {"HEAD", "OPTIONS"}:
                yield method, route.path.replace("{", "").replace("}", "")


@pytest.mark.parametrize("method,path", sorted(set(_protected_routes())))
def test_endpoint_rejects_requests_without_session(client, method, path) -> None:
    response = client.request(method, path)
    assert response.status_code == 401, (method, path, response.status_code)
    assert response.json()["detail"] == "Tu sesión terminó. Vuelve a iniciar sesión."


def test_invalid_token_is_rejected(client) -> None:
    r = client.get("/api/users", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401


def test_legacy_sheets_endpoints_are_gone(client) -> None:
    assert client.get("/api/personas").status_code == 404
    assert client.get("/api/trend").status_code == 404


# ── Login ────────────────────────────────────────────────────────────────────

def test_login_without_password_account(client, monkeypatch) -> None:
    monkeypatch.setattr("api.routes.auth.build_me", lambda uid: {"user": {"id": uid}})
    r = client.post("/api/auth/login", json={"username": "belmont"})
    assert r.status_code == 200
    assert r.json()["token"]


def test_login_requires_correct_password_when_set(client, monkeypatch) -> None:
    monkeypatch.setattr("api.routes.auth.build_me", lambda uid: {"user": {"id": uid}})
    assert client.post("/api/auth/login", json={"username": "sofi"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "sofi", "password": "mal"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "sofi", "password": "secreta123"}).status_code == 200


def test_unknown_user_gets_same_message_as_wrong_password(client) -> None:
    r = client.post("/api/auth/login", json={"username": "nadie"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Usuario o contraseña incorrectos."


# ── Scope reaches the queries ────────────────────────────────────────────────

def test_scope_is_available_inside_queries(client, monkeypatch) -> None:
    seen = {}

    def fake_get_users():
        scope = current_scope()
        seen["scope"] = scope
        return [{"id": "u-belmont", "name": "Belmont"}, {"id": "u-sofi", "name": "Sofi"}]

    monkeypatch.setattr(q, "get_users", fake_get_users)

    # Belmont can see Sofi (she shares with him)...
    r = client.get("/api/users", headers=_auth("u-belmont"))
    assert [u["id"] for u in r.json()] == ["u-belmont", "u-sofi"]
    assert seen["scope"].household_id == "hh-1"

    # ...but Sofi only sees herself (he doesn't share with her)
    r = client.get("/api/users", headers=_auth("u-sofi"))
    assert [u["id"] for u in r.json()] == ["u-sofi"]


def test_out_of_scope_record_is_404_not_500(client, monkeypatch) -> None:
    def boom(*_a, **_k):
        raise NotFoundInScope()

    # transactions_db wraps errors in HTTPException(500) — the cause must win
    monkeypatch.setattr(q, "delete_transaction", boom)
    r = client.delete("/api/transactions/db/otro-grupo", headers=_auth("u-belmont"))
    assert r.status_code == 404
    assert "No encontramos" in r.json()["detail"]


def test_unexpected_errors_show_a_friendly_message(client, monkeypatch) -> None:
    def boom(*_a, **_k):
        raise RuntimeError("relation \"transactions\" does not exist")

    monkeypatch.setattr(q, "get_transactions", boom)
    r = client.get("/api/transactions/db", headers=_auth("u-belmont"))
    assert r.status_code == 500
    assert "transactions" not in r.json()["detail"]   # no technical details on screen


def test_member_cannot_use_admin_endpoints(client) -> None:
    r = client.post("/api/household/invite-code", headers=_auth("u-sofi"))
    assert r.status_code == 403


# ── Chat: the agent only sees the chosen view ────────────────────────────────

@pytest.fixture
def chat_spy(client, monkeypatch):
    seen = {}

    def fake_run_agent(message, history, audience):
        seen["visible"] = current_scope().visible_user_ids
        seen["audience"] = audience
        return "ok"

    monkeypatch.setattr("api.routes.chat.run_agent", fake_run_agent)
    monkeypatch.setattr(q, "get_users", lambda: [
        {"id": "u-belmont", "name": "Belmont"}, {"id": "u-sofi", "name": "Sofi"},
    ])
    return seen


def test_chat_group_view_uses_everyone_visible(client, chat_spy) -> None:
    r = client.post("/api/chat", json={"message": "hola"}, headers=_auth("u-belmont"))
    assert r.status_code == 200
    assert chat_spy["visible"] == ("u-belmont", "u-sofi")
    assert "Belmont, Sofi" in chat_spy["audience"]


def test_chat_individual_view_narrows_the_data(client, chat_spy) -> None:
    client.post("/api/chat", json={"message": "hola", "view_user_id": "u-belmont"}, headers=_auth("u-belmont"))
    assert chat_spy["visible"] == ("u-belmont",)
    assert "their own finances only" in chat_spy["audience"]


def test_chat_cannot_ask_about_someone_not_shared(client, chat_spy) -> None:
    # Belmont doesn't share with Sofi → Sofi can't ask about him
    r = client.post("/api/chat", json={"message": "hola", "view_user_id": "u-belmont"}, headers=_auth("u-sofi"))
    assert r.status_code == 403
    assert "visible" not in chat_spy
