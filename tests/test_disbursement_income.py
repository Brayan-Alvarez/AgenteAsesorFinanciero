"""
test_disbursement_income.py — Retanqueos create (and remove) an income transaction.

Uses the in-memory Supabase stand-in from tests/fake_supabase.py.
"""

import pytest

import db.queries as q
from db.scope import Scope, set_scope
from tests.fake_supabase import FakeSupabase


@pytest.fixture
def sb(monkeypatch):
    fake = FakeSupabase()
    fake.db["users"] = [{"id": "u-belmont", "name": "Belmont", "household_id": "hh"},
                        {"id": "u-sofi", "name": "Sofi", "household_id": "hh"}]
    fake.db["debts"] = [{"id": "d1", "name": "Préstamo mamá", "user_id": "u-belmont",
                         "household_id": "hh", "total_amount": 1_000_000, "status": "paid"}]
    fake.db["categories"] = [{"id": "cat-ingresos", "name": "Ingresos", "household_id": "hh"}]
    monkeypatch.setattr(q, "_sb", lambda: fake)
    set_scope(Scope("u-belmont", "hh", "admin", ("u-belmont", "u-sofi")))
    # get_debt() computes balances with many joins — not under test here
    monkeypatch.setattr(q, "get_debt", lambda _id: {"pending_amount": 0})
    yield fake
    set_scope(None)   # don't leak this scope into other tests


def _incomes(sb):
    return [t for t in sb.db.get("transactions", []) if t["type"] == "income"]


def test_retanqueo_creates_income_for_the_receiver(sb) -> None:
    disb = q.create_debt_disbursement("d1", 500_000, "2026-12-10", received_by="u-sofi")

    [txn] = _incomes(sb)
    assert txn["amount"] == 500_000
    assert txn["date"] == "2026-12-10"
    assert txn["user_id"] == "u-sofi"
    assert txn["description"] == "Retanqueo · Préstamo mamá"
    assert "debt_id" not in txn                    # it's not a payment to the debt
    assert disb["transaction_id"] == txn["id"]
    assert sb.db["debts"][0]["status"] == "active"  # paid debt reactivated


def test_income_does_not_use_the_salary_category(sb) -> None:
    q.create_debt_disbursement("d1", 500_000, "2026-12-10")
    [txn] = _incomes(sb)
    cat = next(c for c in sb.db["categories"] if c["id"] == txn["category_id"])
    assert cat["name"] == "Préstamos recibidos"


def test_receiver_defaults_to_debt_owner(sb) -> None:
    q.create_debt_disbursement("d1", 200_000, "2026-12-10")
    assert _incomes(sb)[0]["user_id"] == "u-belmont"


def test_deleting_retanqueo_deletes_its_income(sb) -> None:
    disb = q.create_debt_disbursement("d1", 500_000, "2026-12-10")
    q.delete_debt_disbursement(disb["id"])
    assert _incomes(sb) == []


def test_backfill_creates_income_once_for_old_retanqueos(sb) -> None:
    sb.db["debt_disbursements"] = [{"id": "old", "debt_id": "d1", "amount": 300_000,
                                    "date": "2026-09-01", "received_by": None,
                                    "income_recorded": False}]
    assert q.record_missing_disbursement_income() == 1
    assert q.record_missing_disbursement_income() == 0   # idempotent
    [txn] = _incomes(sb)
    assert txn["amount"] == 300_000
    assert sb.db["debt_disbursements"][0]["transaction_id"] == txn["id"]


def test_income_deleted_by_hand_is_not_recreated(sb) -> None:
    q.create_debt_disbursement("d1", 500_000, "2026-12-10")
    sb.db["transactions"] = []                     # user deleted the income on purpose
    assert q.record_missing_disbursement_income() == 0
    assert _incomes(sb) == []
