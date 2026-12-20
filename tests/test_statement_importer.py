"""
test_statement_importer.py — build_preview() / commit_import() orchestration.

Supabase queries, the PDF parser and the LLM are replaced with in-memory fakes,
so these tests check only the decisions the importer makes for each row.
"""

from datetime import date
from types import SimpleNamespace

import pytest

from data.statements import importer
from data.statements.models import ParsedStatement, StatementRow

USER = "user-1"
MISC = "cat-misc"
CATEGORIES = [
    {"id": "cat-rest", "name": "Restaurantes y salidas", "icon": "🍽️", "subcategories": []},
    {"id": MISC, "name": "Gastos varios", "icon": "📦", "subcategories": []},
]


@pytest.fixture
def fake(monkeypatch):
    """Patch every external dependency; tests tweak `state` before calling."""
    state = SimpleNamespace(
        rows=[],
        existing=[],
        subscriptions=[],
        rules=[],
        ai_categories={},
        ai_links={},
        ai_error=None,
        ai_calls=[],
        inserted=[],
        updated=[],
        sub_updates=[],
        ai_rules=[],
    )

    def parse(_bytes, _password):
        return ParsedStatement("Davivienda", "9139", date(2026, 10, 8), date(2026, 11, 8), state.rows)

    def suggest_categories(merchants, _cats, _examples):
        state.ai_calls.append([m["key"] for m in merchants])
        found = {m["key"]: state.ai_categories[m["key"]] for m in merchants if m["key"] in state.ai_categories}
        return found, state.ai_error

    q = importer.q
    monkeypatch.setattr(importer, "parse_statement", parse)
    monkeypatch.setattr(importer, "suggest_categories", suggest_categories)
    monkeypatch.setattr(importer, "suggest_subscription_links", lambda subs, merchants: (state.ai_links, None))
    monkeypatch.setattr(q, "get_transactions_between", lambda *_: state.existing)
    monkeypatch.setattr(q, "get_subscriptions", lambda **_: state.subscriptions)
    monkeypatch.setattr(q, "get_categories", lambda: CATEGORIES)
    monkeypatch.setattr(q, "get_merchant_rules", lambda: state.rules)
    monkeypatch.setattr(q, "get_or_create_misc_category", lambda: MISC)
    monkeypatch.setattr(q, "create_statement_import", lambda f: {"id": "imp-1", **f})
    monkeypatch.setattr(q, "update_statement_import", lambda i, **f: {"id": i, **f})
    monkeypatch.setattr(q, "insert_transactions", lambda rows: state.inserted.extend(rows) or rows)
    monkeypatch.setattr(q, "update_transaction", lambda i, **f: state.updated.append((i, f)) or {"id": i, **f})
    monkeypatch.setattr(q, "update_subscription", lambda i, **f: state.sub_updates.append((i, f)))
    monkeypatch.setattr(q, "save_ai_rules", lambda rules: state.ai_rules.extend(rules))
    return state


def _preview(state) -> dict[str, dict]:
    result = importer.build_preview(b"%PDF", "extracto.pdf", USER)
    return {r["description"]: r for r in result["rows"]}


def test_row_statuses(fake) -> None:
    fake.rows = [
        StatementRow(date(2026, 11, 7), "Zip Alitas", 65_000, "0002227"),
        StatementRow(date(2026, 11, 6), "RAILWAY", 16_512, "0001207"),
        StatementRow(date(2026, 11, 5), "TORRE CENTRAL", 19_900, "0000222"),
        StatementRow(date(2026, 10, 8), "PLANTA", 18_796, "0000071"),
        StatementRow(date(2026, 11, 2), "DEVOLUCION", 10_000, "0000999", is_credit=True),
    ]
    fake.subscriptions = [{"id": "s1", "name": "Railway", "amount": 18_000, "is_active": True, "user_id": USER}]
    fake.existing = [
        # manual entry one day before the statement date → near duplicate
        {"id": "m1", "date": "2026-11-06", "amount": 65_000, "type": "expense"},
        # subscription auto-transaction this month
        {"id": "sub-t", "date": "2026-11-01", "amount": 18_000, "type": "expense", "subscription_id": "s1"},
        # PLANTA was imported last month (same bank transaction number)
        {"id": "old", "date": "2026-10-08", "amount": 18_796, "type": "expense",
         "import_id": "imp-0", "external_ref": "0000071"},
    ]
    rows = _preview(fake)

    assert rows["Zip Alitas"]["status"] == "duplicate"
    assert rows["Zip Alitas"]["duplicate"]["level"] == "near"
    assert rows["Zip Alitas"]["default_action"] == "skip"

    assert rows["RAILWAY"]["status"] == "subscription"
    assert rows["RAILWAY"]["default_action"] == "merge"
    assert rows["RAILWAY"]["subscription"]["transaction"]["id"] == "sub-t"

    assert rows["TORRE CENTRAL"]["status"] == "new"
    assert rows["TORRE CENTRAL"]["default_action"] == "import"

    assert rows["PLANTA"]["status"] == "already_imported"
    assert rows["DEVOLUCION"]["status"] == "credit"


def test_previously_imported_rows_are_not_used_as_duplicate_candidates(fake) -> None:
    fake.rows = [StatementRow(date(2026, 11, 7), "Zip Alitas", 65_000, "0002227")]
    fake.existing = [{"id": "x", "date": "2026-11-07", "amount": 65_000, "type": "expense",
                      "import_id": "imp-0", "external_ref": "0005555"}]
    assert _preview(fake)["Zip Alitas"]["status"] == "new"


def test_suggestion_priority_user_rule_then_ai_then_default(fake) -> None:
    fake.rows = [
        StatementRow(date(2026, 11, 6), "JUAN VALDEZ TORRE CENTRAL", 21_420, "1"),
        StatementRow(date(2026, 11, 3), "UBER RIDES", 18_946, "2"),
        StatementRow(date(2026, 11, 2), "COMPRA NACIONAL", 837_200, "3"),
    ]
    fake.rules = [{"pattern": "JUAN VALDEZ TORRE CENTRAL", "source": "user", "category_id": "cat-rest",
                   "display_name": "Café Juan Valdez"}]
    fake.ai_categories = {"UBER RIDES": {"display_name": "Uber", "category_id": MISC, "subcategory_id": None}}
    rows = _preview(fake)

    assert rows["JUAN VALDEZ TORRE CENTRAL"]["suggestion"]["source"] == "user_rule"
    assert rows["JUAN VALDEZ TORRE CENTRAL"]["suggestion"]["display_name"] == "Café Juan Valdez"
    assert rows["UBER RIDES"]["suggestion"]["source"] == "ai"
    assert rows["COMPRA NACIONAL"]["suggestion"]["source"] == "default"
    # Neither the user's merchant nor the generic one was sent to the AI
    assert fake.ai_calls == [["UBER RIDES"]]


def test_ai_subscription_link_is_used(fake) -> None:
    fake.rows = [StatementRow(date(2026, 10, 27), "ANTHROPIC* CLAUDE SUB", 64_219, "1")]
    fake.subscriptions = [{"id": "s1", "name": "Suscripción IA", "amount": 70_000, "is_active": True,
                           "user_id": USER}]
    fake.ai_links = {"s1": "ANTHROPIC CLAUDE SUB"}
    row = _preview(fake)["ANTHROPIC* CLAUDE SUB"]
    assert row["subscription"]["via"] == "ai"
    assert row["default_action"] == "import"   # no auto-transaction that month


def test_commit_applies_each_decision(fake) -> None:
    payload = {
        "user_id": USER, "bank": "Davivienda", "card_last4": "9139",
        "period_start": "2026-10-08", "period_end": "2026-11-08", "file_name": "x.pdf",
        "date_from": "2026-11-01", "date_to": "2026-11-08", "rows_in_file": 10,
        "rows": [
            {"date": "2026-11-03", "description": "UBER RIDES", "merchant_key": "UBER RIDES",
             "amount": 18_946, "action": "import", "display_name": "Uber", "category_id": None,
             "suggestion_source": "ai", "external_ref": "2"},
            {"date": "2026-11-07", "description": "Zip Alitas", "amount": 65_000, "action": "skip"},
            {"date": "2026-11-06", "description": "RAILWAY", "merchant_key": "RAILWAY", "amount": 16_512,
             "action": "merge", "subscription_id": "s1", "merge_transaction_id": "sub-t",
             "link_subscription": True},
        ],
    }
    result = importer.commit_import(payload)

    assert result["rows_imported"] == 1
    assert result["rows_merged"] == 1
    assert result["rows_skipped"] == 8

    uber = fake.inserted[0]
    assert uber["needs_review"] is True
    assert uber["category_id"] == MISC               # no category → Gastos varios
    assert uber["statement_description"] == "UBER RIDES"
    assert uber["import_id"] == "imp-1"

    assert fake.updated == [("sub-t", {"amount": 16_512, "date": "2026-11-06",
                                       "notes": "Monto real según extracto Davivienda"})]
    assert fake.sub_updates == [("s1", {"statement_match": "RAILWAY"})]
    assert [r["pattern"] for r in fake.ai_rules] == ["UBER RIDES"]


def test_ai_failure_is_reported_as_a_warning(fake) -> None:
    fake.rows = [
        StatementRow(date(2026, 11, 3), "UBER RIDES", 18_946, "1"),
        StatementRow(date(2026, 11, 4), "CARULLA CASTILLA", 365_400, "2"),
    ]
    fake.ai_error = "La API key de Gemini no es válida o no tiene permisos."
    result = importer.build_preview(b"%PDF", "x.pdf", USER)

    assert result["ai_warning"]["message"] == fake.ai_error
    assert result["ai_warning"]["missing_suggestions"] == 2
    # The import still works: rows fall back to "Gastos varios"
    assert all(r["suggestion"]["source"] == "default" for r in result["rows"])


def test_no_warning_when_ai_works(fake) -> None:
    fake.rows = [StatementRow(date(2026, 11, 3), "UBER RIDES", 18_946, "1")]
    fake.ai_categories = {"UBER RIDES": {"display_name": "Uber", "category_id": MISC, "subcategory_id": None}}
    assert importer.build_preview(b"%PDF", "x.pdf", USER)["ai_warning"] is None
