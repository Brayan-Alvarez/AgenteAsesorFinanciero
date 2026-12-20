"""
test_statement_matching.py — Merchant normalization, learned rules, duplicate
detection and subscription matching for the statement importer (no DB / LLM).
"""

from datetime import date

import pytest

from data.statements.matching import find_duplicates, match_subscriptions
from data.statements.merchants import find_rule, is_generic, merchant_key, pretty_name


def _row(index: int, day: str, amount: int, desc: str = "X", is_credit: bool = False) -> dict:
    return {
        "index": index, "date": date.fromisoformat(day), "amount": amount,
        "key": merchant_key(desc), "is_credit": is_credit,
    }


# ── Merchant keys ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("PAYU*NINTENDO ESHOP CO", "NINTENDO ESHOP CO"),        # processor prefix stripped
    ("ANTHROPIC* CLAUDE SUB", "ANTHROPIC CLAUDE SUB"),      # real brand before * is kept
    ("PWSCCO*METROPOLIS CENTRO COMER", "METROPOLIS CENTRO COMER"),
    ("Juan Valdez  Torre Central", "JUAN VALDEZ TORRE CENTRAL"),
    ("APPLE.COM/BILL", "APPLE.COM/BILL"),
    ("Café Olé", "CAFE OLE"),
])
def test_merchant_key(raw: str, expected: str) -> None:
    assert merchant_key(raw) == expected


def test_generic_descriptions_are_detected() -> None:
    assert is_generic(merchant_key("COMPRA NACIONAL"))
    assert not is_generic(merchant_key("CARULLA CASTILLA"))


def test_pretty_name() -> None:
    assert pretty_name("JUAN VALDEZ TORRE CENTRAL") == "Juan Valdez Torre Central"


# ── Learned rules ─────────────────────────────────────────────────────────────

def _rule(pattern: str, source: str, cat: str, updated: str = "2026-01-01") -> dict:
    return {"pattern": pattern, "source": source, "category_id": cat, "updated_at": updated}


def test_exact_user_rule_beats_exact_ai_rule() -> None:
    rules = [_rule("UBER RIDES", "ai", "transporte-ai"), _rule("UBER RIDES", "user", "transporte-user")]
    match = find_rule("UBER RIDES", rules)
    assert match.rule["category_id"] == "transporte-user"
    assert match.source == "user_rule"


def test_similar_rule_matches_other_branch_of_same_brand() -> None:
    rules = [_rule("JUAN VALDEZ TORRE CENTRAL", "user", "cafes")]
    match = find_rule("JUAN VALDEZ GRAN ESTACION 2", rules)
    assert match.kind == "similar"
    assert match.rule["category_id"] == "cafes"


def test_exact_rule_beats_similar_rule() -> None:
    rules = [_rule("JUAN VALDEZ TORRE CENTRAL", "user", "cafes"),
             _rule("JUAN VALDEZ GRAN ESTACION 2", "ai", "restaurantes")]
    assert find_rule("JUAN VALDEZ GRAN ESTACION 2", rules).rule["category_id"] == "restaurantes"


def test_generic_descriptions_never_use_rules() -> None:
    rules = [_rule("COMPRA NACIONAL", "user", "mercado")]
    assert find_rule("COMPRA NACIONAL", rules) is None


def test_different_brand_is_not_similar() -> None:
    rules = [_rule("CENTRO COMERCIAL Y DE NEGOCIOS", "user", "parqueadero")]
    assert find_rule("CIUDADELA COMERCIAL UNICENTRO", rules) is None


# ── Duplicates (statement vs. registered) ─────────────────────────────────────

def _txn(id_: str, day: str, amount: int, **extra) -> dict:
    return {"id": id_, "date": day, "amount": amount, **extra}


def test_same_day_same_amount_is_exact_duplicate() -> None:
    rows = [_row(0, "2026-11-07", 65_000)]
    result = find_duplicates(rows, [_txn("t1", "2026-11-07", 65_000)])
    assert result[0][0]["id"] == "t1"
    assert result[0][1] == "exact"


def test_one_day_late_is_near_duplicate() -> None:
    rows = [_row(0, "2026-11-08", 65_000)]
    result = find_duplicates(rows, [_txn("t1", "2026-11-07", 65_000)])
    assert result[0][1] == "near"


def test_two_days_apart_is_not_a_duplicate() -> None:
    rows = [_row(0, "2026-11-09", 65_000)]
    assert find_duplicates(rows, [_txn("t1", "2026-11-07", 65_000)]) == {}


def test_pairing_is_one_to_one() -> None:
    # Two identical purchases in the statement, only one registered by hand
    rows = [_row(0, "2026-10-31", 95_580), _row(1, "2026-10-31", 95_580)]
    result = find_duplicates(rows, [_txn("t1", "2026-10-31", 95_580)])
    assert len(result) == 1


def test_exact_match_is_preferred_over_near_match() -> None:
    # Row 0 (Nov 6) could pair ±1 with t1 (Nov 7), but row 1 (Nov 7) is the exact one
    rows = [_row(0, "2026-11-06", 20_000), _row(1, "2026-11-07", 20_000)]
    result = find_duplicates(rows, [_txn("t1", "2026-11-07", 20_000)])
    assert set(result) == {1}
    assert result[1][1] == "exact"


def test_different_amount_is_not_a_duplicate() -> None:
    rows = [_row(0, "2026-11-07", 65_000)]
    assert find_duplicates(rows, [_txn("t1", "2026-11-07", 65_001)]) == {}


# ── Subscriptions ─────────────────────────────────────────────────────────────

def _sub(id_: str, name: str, amount: int, **extra) -> dict:
    return {"id": id_, "name": name, "amount": amount, **extra}


def test_subscription_matched_by_name_with_varying_usd_amount() -> None:
    rows = [_row(0, "2026-11-06", 16_512, "RAILWAY")]
    subs = [_sub("s1", "Railway", 18_000)]
    sub_txns = [_txn("t1", "2026-11-05", 18_000, subscription_id="s1")]
    m = match_subscriptions(rows, subs, sub_txns)[0]
    assert m.subscription["id"] == "s1"
    assert m.transaction["id"] == "t1"
    assert m.via == "name"


def test_saved_statement_match_link_is_used() -> None:
    rows = [_row(0, "2026-10-27", 64_219, "ANTHROPIC* CLAUDE SUB")]
    subs = [_sub("s1", "Claude Pro", 70_000, statement_match="ANTHROPIC CLAUDE SUB")]
    assert match_subscriptions(rows, subs, [])[0].via == "link"


def test_ai_link_is_used_when_name_does_not_match() -> None:
    rows = [_row(0, "2026-10-20", 88_638, "APPLE.COM/BILL")]
    subs = [_sub("s1", "iCloud 2TB", 86_900)]
    assert match_subscriptions(rows, subs, []) == {}
    m = match_subscriptions(rows, subs, [], ai_links={"s1": "APPLE.COM/BILL"})[0]
    assert m.via == "ai"
    assert m.transaction is None   # no auto-transaction that month → row gets imported linked


def test_same_merchant_two_subscriptions_pick_closest_amount() -> None:
    rows = [_row(0, "2026-11-04", 10_098, "APPLE.COM/BILL"),
            _row(1, "2026-11-20", 88_638, "APPLE.COM/BILL")]
    subs = [_sub("small", "Apple", 9_900, statement_match="APPLE.COM/BILL"),
            _sub("big", "Apple One", 86_900, statement_match="APPLE.COM/BILL")]
    result = match_subscriptions(rows, subs, [])
    assert result[0].subscription["id"] == "small"
    assert result[1].subscription["id"] == "big"


def test_amount_far_from_subscription_is_not_matched() -> None:
    rows = [_row(0, "2026-11-04", 300_000, "NETFLIX")]
    assert match_subscriptions(rows, [_sub("s1", "Netflix", 44_900)], []) == {}


def test_one_charge_per_subscription_per_month() -> None:
    rows = [_row(0, "2026-10-29", 44_900, "NETFLIX"), _row(1, "2026-11-29", 44_900, "NETFLIX")]
    result = match_subscriptions(rows, [_sub("s1", "Netflix", 44_900)], [])
    assert set(result) == {0, 1}   # October and November are separate charges
