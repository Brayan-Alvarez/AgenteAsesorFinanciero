"""
test_disbursement_income.py — Retanqueos create (and remove) an income transaction.

Uses a tiny in-memory stand-in for the Supabase client that supports only the
query-builder calls these functions make.
"""

import uuid

import pytest

import db.queries as q


class _Result:
    def __init__(self, data):
        self.data = data


class _Query:
    """Minimal PostgREST-like builder over a list of dicts."""

    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters, self.op, self.payload, self.single_row = [], "select", None, False

    # builders
    def select(self, *_a, **_k): self.op = "select"; return self
    def insert(self, payload): self.op, self.payload = "insert", payload; return self
    def update(self, payload): self.op, self.payload = "update", payload; return self
    def delete(self): self.op = "delete"; return self
    def eq(self, col, val): self.filters.append(lambda r: r.get(col) == val); return self
    def in_(self, col, vals): self.filters.append(lambda r: r.get(col) in vals); return self
    def limit(self, _n): return self
    def single(self): self.single_row = True; return self

    def execute(self):
        rows = self.db.setdefault(self.table, [])
        match = [r for r in rows if all(f(r) for f in self.filters)]
        if self.op == "insert":
            new = [{"id": str(uuid.uuid4()), **p} for p in
                   (self.payload if isinstance(self.payload, list) else [self.payload])]
            rows.extend(new)
            return _Result(new)
        if self.op == "update":
            for r in match:
                r.update(self.payload)
            return _Result(match)
        if self.op == "delete":
            self.db[self.table] = [r for r in rows if r not in match]
            return _Result(match)
        return _Result((match[0] if match else None) if self.single_row else match)


class _FakeSupabase:
    def __init__(self):
        self.db = {}

    def table(self, name):
        return _Query(self.db, name)


@pytest.fixture
def sb(monkeypatch):
    fake = _FakeSupabase()
    fake.db["users"] = [{"id": "u-belmont", "name": "Belmont"}, {"id": "u-sofi", "name": "Sofi"}]
    fake.db["debts"] = [{"id": "d1", "name": "Préstamo mamá", "user_id": "u-belmont",
                         "total_amount": 1_000_000, "status": "paid"}]
    fake.db["categories"] = [{"id": "cat-ingresos", "name": "Ingresos"}]
    monkeypatch.setattr(q, "_sb", lambda: fake)
    # get_debt() computes balances with many joins — not under test here
    monkeypatch.setattr(q, "get_debt", lambda _id: {"pending_amount": 0})
    return fake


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
