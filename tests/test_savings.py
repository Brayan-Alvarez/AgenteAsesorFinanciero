"""
test_savings.py — Savings products (CDT, fondos, bolsillos): balances, movements,
the transactions they create, and data isolation. In-memory Supabase fake.
"""

from datetime import date, timedelta

import pytest

import db.queries as q
from db.scope import NotAllowed, NotFoundInScope, Scope, set_scope
from tests.fake_supabase import FakeSupabase

BELMONT = Scope("belmont", "hh-1", "admin", ("belmont",))


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase({
        "users": [{"id": "belmont", "household_id": "hh-1"}, {"id": "sofi", "household_id": "hh-1"}],
        "categories": [],
        "savings_products": [
            # Sofi doesn't share with Belmont → her private pocket must stay invisible
            {"id": "sofi-pocket", "household_id": "hh-1", "user_id": "sofi", "type": "pocket",
             "name": "Bolsillo Sofi", "opening_balance": 900_000, "status": "active"},
        ],
    })
    monkeypatch.setattr(q, "_sb", lambda: fake)
    set_scope(BELMONT)
    yield fake
    set_scope(None)


def _new_pocket(balance=1_000_000, rate=10.0):
    return q.create_savings_product("pocket", "Bolsillo viaje", balance, user_id="belmont", annual_rate=rate)


def test_new_product_starts_with_its_current_balance_and_projections(db) -> None:
    p = _new_pocket()
    assert p["balance"] == 1_000_000
    assert p["value_in_12m"] == 1_100_000          # 10% EA
    assert 7_900 <= p["monthly_yield"] <= 8_000     # (1.10)^(1/12) − 1 ≈ 0.797%
    assert p["household_id"] == "hh-1"
    assert not db.db.get("transactions")            # opening balance isn't this month's spending


def test_deposit_counts_as_savings_in_the_month(db) -> None:
    p = _new_pocket()
    q.create_savings_movement(p["id"], "deposit", 200_000, "2026-12-15")
    assert q.get_savings_product(p["id"])["balance"] == 1_200_000
    [txn] = db.db["transactions"]
    assert txn["type"] == "expense" and txn["amount"] == 200_000
    cat = next(c for c in db.db["categories"] if c["id"] == txn["category_id"])
    assert cat["name"] == "Ahorro e inversión"      # Dashboard counts this as saved, not spent


def test_withdrawal_comes_back_as_non_recurring_income(db) -> None:
    p = _new_pocket()
    q.create_savings_movement(p["id"], "withdrawal", 300_000, "2026-12-15")
    assert q.get_savings_product(p["id"])["balance"] == 700_000
    [txn] = db.db["transactions"]
    assert txn["type"] == "income"
    assert next(c for c in db.db["categories"] if c["id"] == txn["category_id"])["name"] == "Retiros de ahorro"


def test_movement_can_skip_the_month_transactions(db) -> None:
    p = _new_pocket()
    q.create_savings_movement(p["id"], "deposit", 50_000, "2026-12-15", record_transaction=False)
    assert q.get_savings_product(p["id"])["balance"] == 1_050_000
    assert not db.db.get("transactions")


def test_cannot_withdraw_more_than_the_balance(db) -> None:
    p = _new_pocket(balance=100_000)
    with pytest.raises(NotAllowed):
        q.create_savings_movement(p["id"], "withdrawal", 100_001, "2026-12-15")


def test_update_balance_records_the_yield_without_transactions(db) -> None:
    p = _new_pocket()
    updated = q.update_savings_balance(p["id"], 1_025_000, "2026-12-31")
    assert updated["balance"] == 1_025_000
    assert updated["total_yield"] == 25_000
    assert not db.db.get("transactions")


def test_deleting_a_movement_removes_its_transaction(db) -> None:
    p = _new_pocket()
    move = q.create_savings_movement(p["id"], "deposit", 200_000, "2026-12-15")
    q.delete_savings_movement(move["id"])
    assert q.get_savings_product(p["id"])["balance"] == 1_000_000
    assert db.db["transactions"] == []


def test_cdt_value_at_maturity(db) -> None:
    maturity = (date.today() + timedelta(days=365)).isoformat()
    p = q.create_savings_product("cdt", "CDT 12 meses", 10_000_000, user_id="belmont",
                                 annual_rate=12.0, maturity_date=maturity)
    assert p["value_at_maturity"] == 11_200_000


def test_private_products_of_others_are_invisible(db) -> None:
    _new_pocket()
    assert [p["name"] for p in q.get_savings_products()] == ["Bolsillo viaje"]
    with pytest.raises(NotFoundInScope):
        q.create_savings_movement("sofi-pocket", "withdrawal", 1_000, "2026-12-15")


def test_shared_products_are_visible_to_the_group(db) -> None:
    shared = q.create_savings_product("fund", "Fondo del hogar", 5_000_000, user_id=None)
    assert shared["user_id"] is None
    assert "Fondo del hogar" in [p["name"] for p in q.get_savings_products()]
