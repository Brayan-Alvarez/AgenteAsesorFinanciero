"""
matching.py — Compare statement rows against what's already registered.

Two independent checks, both pure functions (no DB) so they're easy to test:

1. find_duplicates() — statement rows vs. transactions the user already has
   (manual ones, gastos fijos...). Same amount and same day, or ±1 day because
   card charges sometimes post a day late. Pairing is strictly 1-to-1: two
   identical $95.580 charges on the same day in the statement are two
   purchases, and only as many as exist in the app get flagged. Rows of the
   statement are NEVER compared with each other.

2. match_subscriptions() — statement rows vs. subscriptions. Amount can't be
   used for these (USD charges move with the exchange rate), so we match by
   merchant name within the same month, and only loosely check the amount
   (±25%) to tell apart several subscriptions billed by the same merchant
   (e.g. two Apple charges of $10.098 and $88.638).

`rows` here are dicts with: index, date (datetime.date), amount, key, is_credit.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Callable

from data.statements.merchants import strong_tokens

DUPLICATE_WINDOW_DAYS = 1
SUBSCRIPTION_AMOUNT_TOLERANCE = 0.25


def _as_date(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value[:10])


# ── Duplicates (statement vs. registered transactions) ────────────────────────

def find_duplicates(rows: list[dict], existing: list[dict]) -> dict[int, tuple[dict, str]]:
    """Map row index → (existing transaction, "exact" | "near").

    Exact-date pairs are resolved first across ALL rows, so a ±1 day match
    can never "steal" a transaction that exactly matches another row.
    """
    matches: dict[int, tuple[dict, str]] = {}
    used_ids: set[str] = set()
    ordered = sorted(rows, key=lambda r: (r["date"], r["index"]))

    for window, level in ((0, "exact"), (DUPLICATE_WINDOW_DAYS, "near")):
        for row in ordered:
            if row["index"] in matches:
                continue
            for txn in existing:
                if txn["id"] in used_ids or txn["amount"] != row["amount"]:
                    continue
                if abs((_as_date(txn["date"]) - row["date"]).days) <= window:
                    used_ids.add(txn["id"])
                    matches[row["index"]] = (txn, level)
                    break
    return matches


# ── Subscriptions ─────────────────────────────────────────────────────────────

@dataclass
class SubscriptionMatch:
    subscription: dict
    transaction: dict | None   # the auto-created subscription transaction that month, if any
    via: str                   # "link" (saved statement_match) | "ai" | "name"


def _matcher_for(sub: dict, ai_links: dict[str, str]) -> tuple[Callable[[str], bool], str] | None:
    """How to recognize this subscription's rows, from most to least reliable."""
    if sub.get("statement_match"):
        pattern = sub["statement_match"]
        return (lambda key: pattern in key), "link"
    if sub["id"] in ai_links:
        ai_key = ai_links[sub["id"]]
        return (lambda key: key == ai_key), "ai"
    tokens = strong_tokens(sub["name"])
    if tokens:
        return (lambda key: any(t in key for t in tokens)), "name"
    return None


def _close_amount(amount: int, expected: int) -> bool:
    return abs(amount - expected) <= SUBSCRIPTION_AMOUNT_TOLERANCE * max(expected, 1)


def match_subscriptions(
    rows: list[dict],
    subscriptions: list[dict],
    subscription_txns: list[dict],
    ai_links: dict[str, str] | None = None,
) -> dict[int, SubscriptionMatch]:
    """Map row index → SubscriptionMatch. At most one row per subscription per month."""
    ai_links = ai_links or {}
    result: dict[int, SubscriptionMatch] = {}
    used_txn_ids: set[str] = set()

    # Saved links first: they're confirmed by the user, so they get first pick
    via_rank = {"link": 0, "ai": 1, "name": 2}
    prepared = []
    for sub in subscriptions:
        found = _matcher_for(sub, ai_links)
        if found:
            prepared.append((sub, *found))
    prepared.sort(key=lambda item: via_rank[item[2]])

    for sub, matcher, via in prepared:
        by_month: dict[tuple[int, int], list[dict]] = defaultdict(list)
        for row in rows:
            if (row["index"] not in result and not row["is_credit"]
                    and matcher(row["key"]) and _close_amount(row["amount"], sub["amount"])):
                by_month[(row["date"].year, row["date"].month)].append(row)

        for (year, month), candidates in by_month.items():
            best = min(candidates, key=lambda r: (abs(r["amount"] - sub["amount"]), r["index"]))
            txn = next(
                (t for t in subscription_txns
                 if t.get("subscription_id") == sub["id"] and t["id"] not in used_txn_ids
                 and _as_date(t["date"]).year == year and _as_date(t["date"]).month == month),
                None,
            )
            if txn:
                used_txn_ids.add(txn["id"])
            result[best["index"]] = SubscriptionMatch(sub, txn, via)

    return result
