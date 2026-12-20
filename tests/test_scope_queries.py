"""
test_scope_queries.py — Data isolation between groups and between people.

Setup: group "hh-1" with Belmont, Sofi and Pablo, plus another group "hh-2".
Sofi shares with Belmont; Pablo shares with nobody. Queries run as Belmont.
"""

import pytest

import db.queries as q
from db.scope import NoScopeError, NotAllowed, NotFoundInScope, Scope, set_scope
from tests.fake_supabase import FakeSupabase

BELMONT = Scope("belmont", "hh-1", "admin", ("belmont", "sofi"))


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase({
        "users": [
            {"id": "belmont", "name": "Belmont", "household_id": "hh-1"},
            {"id": "sofi",    "name": "Sofi",    "household_id": "hh-1"},
            {"id": "pablo",   "name": "Pablo",   "household_id": "hh-1"},
            {"id": "ana",     "name": "Ana",     "household_id": "hh-2"},
        ],
        "categories": [
            {"id": "cat-1", "name": "Mercado", "household_id": "hh-1", "sort_order": 1, "is_active": True, "subcategories": []},
            {"id": "cat-2", "name": "Mercado", "household_id": "hh-2", "sort_order": 1, "is_active": True, "subcategories": []},
        ],
        "transactions": [
            {"id": "t-belmont", "user_id": "belmont", "household_id": "hh-1", "category_id": "cat-1"},
            {"id": "t-sofi",    "user_id": "sofi",    "household_id": "hh-1", "category_id": "cat-1"},
            {"id": "t-pablo",   "user_id": "pablo",   "household_id": "hh-1", "category_id": "cat-1"},
            {"id": "t-shared",  "user_id": None,      "household_id": "hh-1", "category_id": "cat-1"},
            {"id": "t-ana",     "user_id": "ana",     "household_id": "hh-2", "category_id": "cat-2"},
        ],
        "debts": [
            {"id": "d-shared", "user_id": None,    "household_id": "hh-1", "total_amount": 1, "name": "Hogar"},
            {"id": "d-pablo",  "user_id": "pablo", "household_id": "hh-1", "total_amount": 1, "name": "Pablo"},
            {"id": "d-ana",    "user_id": "ana",   "household_id": "hh-2", "total_amount": 1, "name": "Ana"},
        ],
    })
    monkeypatch.setattr(q, "_sb", lambda: fake)
    set_scope(BELMONT)
    yield fake
    set_scope(None)


def test_transactions_only_from_visible_people_and_shared(db) -> None:
    ids = {t["id"] for t in q.get_transactions()}
    assert ids == {"t-belmont", "t-sofi", "t-shared"}     # not Pablo (doesn't share), not Ana (other group)


def test_categories_only_from_own_group(db) -> None:
    assert [c["id"] for c in q.get_categories()] == ["cat-1"]


def test_debts_include_shared_but_not_private_of_others(db) -> None:
    assert {d["id"] for d in q.get_debts()} == {"d-shared"}


def test_cannot_delete_a_transaction_of_someone_not_visible(db) -> None:
    with pytest.raises(NotFoundInScope):
        q.delete_transaction("t-pablo")
    with pytest.raises(NotFoundInScope):
        q.delete_transaction("t-ana")
    assert len(db.db["transactions"]) == 5


def test_can_edit_transactions_of_someone_who_shares(db) -> None:
    q.update_transaction("t-sofi", description="Arepas")
    assert next(t for t in db.db["transactions"] if t["id"] == "t-sofi")["description"] == "Arepas"


def test_cannot_create_data_for_someone_not_visible(db) -> None:
    with pytest.raises(NotAllowed):
        q.create_transaction("pablo", "2026-12-01", "cat-1", "x", 1000, "expense")


def test_cannot_use_another_groups_category(db) -> None:
    with pytest.raises(NotFoundInScope):
        q.create_transaction("belmont", "2026-12-01", "cat-2", "x", 1000, "expense")


def test_new_categories_belong_to_the_group(db) -> None:
    created = q.create_category("Viajes", "✈️", "#000000", "variable")
    assert created["household_id"] == "hh-1"


def test_system_categories_are_created_per_group(db) -> None:
    # hh-2 has no "Ingresos"; asking as Belmont must create it in hh-1 only
    cat_id = q._get_or_create_income_category()
    assert next(c for c in db.db["categories"] if c["id"] == cat_id)["household_id"] == "hh-1"


def test_queries_fail_closed_without_a_session(db) -> None:
    set_scope(None)
    with pytest.raises(NoScopeError):
        q.get_transactions()


def test_users_never_include_password_hash(db) -> None:
    db.db["users"][0]["password_hash"] = "pbkdf2_sha256$..."
    # the fake ignores column lists, so check the field list itself
    assert "password_hash" not in q.USER_PUBLIC_FIELDS
