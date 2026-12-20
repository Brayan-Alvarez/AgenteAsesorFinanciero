"""
importer.py — Orchestrates a bank statement import in two steps.

    1. build_preview()  — parse the PDF and annotate every row. Saves NOTHING.
         · already imported before?   (same bank transaction number + date + amount)
         · is it a subscription charge? (matching.match_subscriptions)
         · is it a likely duplicate of something registered? (matching.find_duplicates)
         · suggested name + category   (learned rules → Gemini → "Gastos varios")
       The frontend shows this so the user decides what to import.

    2. commit_import()  — persist the user's decisions: create the import record,
       insert the chosen rows as "por categorizar" (needs_review=True), update
       subscription transactions with the real charged amount, and remember
       the AI's suggestions as rules for next month.

Later, review_transactions() is called when the user confirms names/categories;
every confirmation becomes a USER rule, which always beats AI rules.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import db.queries as q
from agent.statement_ai import suggest_categories, suggest_subscription_links
from data.statements import parse_statement
from data.statements.matching import find_duplicates, match_subscriptions
from data.statements.merchants import find_rule, is_generic, merchant_key, pretty_name

logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# 1. PREVIEW
# ══════════════════════════════════════════════════════════════════════════════

def build_preview(pdf_bytes: bytes, file_name: str | None, user_id: str,
                  password: str | None = None) -> dict:
    """Parse a statement and annotate its rows for the review screen (read-only)."""
    statement = parse_statement(pdf_bytes, password)

    rows = [
        {
            "index":        i,
            "date":         r.date,
            "description":  r.description,
            "key":          merchant_key(r.description),
            "amount":       r.amount,
            "external_ref": r.external_ref,
            "notes":        r.notes,
            "is_credit":    r.is_credit,
        }
        for i, r in enumerate(statement.rows)
    ]

    # Everything the user already has around the statement dates (±1 day margin)
    first = min(r["date"] for r in rows) - timedelta(days=1)
    last  = max(r["date"] for r in rows) + timedelta(days=1)
    existing = q.get_transactions_between(user_id, str(first), str(last))
    previously_imported = [t for t in existing if t.get("import_id")]
    # Only transactions NOT coming from an import are compared for duplicates
    registered = [t for t in existing if not t.get("import_id") and t["type"] == "expense"]

    already = _already_imported(rows, previously_imported)
    pending = [r for r in rows if r["index"] not in already]

    sub_matches, sub_ai_error = _match_subscriptions(pending, registered, user_id)
    used_txn_ids = {m.transaction["id"] for m in sub_matches.values() if m.transaction}

    duplicates = find_duplicates(
        [r for r in pending if r["index"] not in sub_matches and not r["is_credit"]],
        [t for t in registered if t["id"] not in used_txn_ids],
    )

    suggestions, ai_count, ai_missing, cat_ai_error = _suggest(
        [r for r in pending if r["index"] not in sub_matches]
    )

    # If Gemini failed, tell the user (instead of silently falling back to "Gastos varios")
    ai_error = cat_ai_error or sub_ai_error
    ai_warning = {
        "message":                ai_error,
        "missing_suggestions":    ai_missing,              # merchants left without an AI suggestion
        "subscriptions_affected": sub_ai_error is not None,  # some subscriptions may not be matched
    } if ai_error else None

    out_rows = []
    for r in rows:
        out = {
            "index":         r["index"],
            "date":          str(r["date"]),
            "description":   r["description"],
            "merchant_key":  r["key"],
            "amount":        r["amount"],
            "external_ref":  r["external_ref"],
            "notes":         r["notes"],
            "is_credit":     r["is_credit"],
            "duplicate":     None,
            "subscription":  None,
            "suggestion":    suggestions.get(r["key"]),
        }
        if r["index"] in already:
            out.update(status="already_imported", default_action="skip")
        elif r["index"] in sub_matches:
            m = sub_matches[r["index"]]
            out.update(
                status="subscription",
                # Existing auto-transaction → replace its amount with the real one.
                # None this month → import this row linked to the subscription.
                default_action="merge" if m.transaction else "import",
                subscription={
                    "id":          m.subscription["id"],
                    "name":        m.subscription["name"],
                    "icon":        m.subscription.get("icon") or "🔄",
                    "color":       m.subscription.get("color") or "#6366f1",
                    "amount":      m.subscription["amount"],
                    "via":         m.via,
                    "transaction": _txn_summary(m.transaction) if m.transaction else None,
                },
                suggestion={
                    "display_name":   m.subscription["name"],
                    "category_id":    m.subscription.get("category_id"),
                    "subcategory_id": m.subscription.get("subcategory_id"),
                    "source":         "subscription",
                },
            )
        elif r["is_credit"]:
            # Refunds/credits: shown but not imported unless the user opts in
            out.update(status="credit", default_action="skip")
        elif r["index"] in duplicates:
            txn, level = duplicates[r["index"]]
            out.update(
                status="duplicate",
                default_action="skip",
                duplicate={"level": level, "transaction": _txn_summary(txn)},
            )
        else:
            out.update(status="new", default_action="import")
        out_rows.append(out)

    return {
        "bank":           statement.bank,
        "card_last4":     statement.card_last4,
        "period_start":   str(statement.period_start) if statement.period_start else None,
        "period_end":     str(statement.period_end) if statement.period_end else None,
        "file_name":      file_name,
        "user_id":        user_id,
        "ai_suggestions": ai_count,
        "ai_warning":     ai_warning,
        "rows":           out_rows,
    }


def _already_imported(rows: list[dict], imported: list[dict]) -> set[int]:
    """Rows whose bank transaction number was already imported (same date + amount)."""
    seen = {(t.get("external_ref"), t["date"][:10], t["amount"]) for t in imported if t.get("external_ref")}
    return {
        r["index"] for r in rows
        if r["external_ref"] and (r["external_ref"], str(r["date"]), r["amount"]) in seen
    }


def _match_subscriptions(rows: list[dict], registered: list[dict], user_id: str) -> tuple[dict, str | None]:
    """Subscription matching: saved links + name first; AI only for the ones still unmatched.

    Returns (matches, AI error message or None)."""
    subs = [s for s in q.get_subscriptions(include_inactive=True)
            if s.get("user_id") in (user_id, None)]
    if not subs:
        return {}, None
    sub_txns = [t for t in registered if t.get("subscription_id")]
    matches = match_subscriptions(rows, subs, sub_txns)

    matched_sub_ids = {m.subscription["id"] for m in matches.values()}
    unlinked = [s for s in subs
                if s.get("is_active") and not s.get("statement_match") and s["id"] not in matched_sub_ids]
    if not unlinked:
        return matches, None

    candidates = _merchant_list([r for r in rows if r["index"] not in matches and not r["is_credit"]])
    ai_links, error = suggest_subscription_links(
        [{"id": s["id"], "name": s["name"], "amount": s["amount"]} for s in unlinked],
        candidates,
    )
    return (match_subscriptions(rows, subs, sub_txns, ai_links) if ai_links else matches), error


def _merchant_list(rows: list[dict]) -> list[dict]:
    """Unique, non-generic merchant keys with the amounts seen for each (AI context)."""
    merchants: dict[str, list[int]] = {}
    for r in rows:
        if not is_generic(r["key"]):
            merchants.setdefault(r["key"], []).append(r["amount"])
    return [{"key": k, "amounts": v} for k, v in merchants.items()]


def _suggest(rows: list[dict]) -> tuple[dict[str, dict], int, int, str | None]:
    """Suggested display name + category per merchant key.

    Returns (suggestions, #answered by the AI, #that needed the AI but got nothing, AI error).

    Priority: exact rule (user > AI) → similar USER rule → fresh AI → similar AI rule → default.
    """
    categories = q.get_categories()   # active only
    active_ids = {c["id"] for c in categories}
    rules = [r for r in q.get_merchant_rules() if r.get("category_id") in active_ids]
    misc_id = q.get_or_create_misc_category()

    def from_rule(match) -> dict:
        return {
            "display_name":   match.rule.get("display_name") or pretty_name(match.rule["pattern"]),
            "category_id":    match.rule["category_id"],
            "subcategory_id": match.rule.get("subcategory_id"),
            "source":         match.source,
        }

    suggestions: dict[str, dict] = {}
    weak: dict[str, object] = {}      # similar AI rules, used only if the AI has nothing better
    need_ai: list[dict] = []

    for merchant in _merchant_list(rows):
        key = merchant["key"]
        match = find_rule(key, rules)
        if match and (match.kind == "exact" or match.rule.get("source") == "user"):
            suggestions[key] = from_rule(match)
        else:
            if match:
                weak[key] = match
            need_ai.append(merchant)

    ai, ai_error = suggest_categories(
        need_ai, categories, [r for r in rules if r.get("source") == "user"]
    ) if need_ai else ({}, None)

    for merchant in need_ai:
        key = merchant["key"]
        if key in ai:
            suggestions[key] = {**ai[key], "source": "ai"}
        elif key in weak:
            suggestions[key] = from_rule(weak[key])

    # Anything left (generic "COMPRA NACIONAL", AI unavailable...) → Gastos varios
    for r in rows:
        suggestions.setdefault(r["key"], {
            "display_name":   pretty_name(r["key"]),
            "category_id":    misc_id,
            "subcategory_id": None,
            "source":         "default",
        })
    missing = sum(1 for m in need_ai if m["key"] not in ai)
    return suggestions, len(ai), missing, ai_error


def _txn_summary(txn: dict) -> dict:
    """The fields of an existing transaction the review screen needs to show."""
    if txn.get("subscription_id"):
        origin = "subscription"
    elif txn.get("recurring_expense_id"):
        origin = "recurring"
    elif txn.get("debt_id"):
        origin = "debt"
    else:
        origin = "manual"
    return {
        "id":             txn["id"],
        "date":           txn["date"][:10],
        "amount":         txn["amount"],
        "description":    txn.get("description"),
        "category_id":    txn.get("category_id"),
        "subcategory_id": txn.get("subcategory_id"),
        "origin":         origin,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 2. COMMIT
# ══════════════════════════════════════════════════════════════════════════════

def commit_import(data: dict) -> dict:
    """Persist the user's decisions from the review screen.

    data: ImportCommit payload (see api/models.py). Only rows inside the chosen
    date range are sent; anything else in the file counts as skipped.
    """
    imp = q.create_statement_import({
        "user_id":      data["user_id"],
        "bank":         data["bank"],
        "card_last4":   data.get("card_last4"),
        "period_start": data.get("period_start"),
        "period_end":   data.get("period_end"),
        "date_from":    data["date_from"],
        "date_to":      data["date_to"],
        "file_name":    data.get("file_name"),
        "rows_in_file": data["rows_in_file"],
    })

    misc_id = None
    to_insert: list[dict] = []
    ai_rules: list[dict] = []
    merged = 0

    for row in data["rows"]:
        action = row["action"]
        if action == "skip":
            continue

        if action == "merge" and row.get("merge_transaction_id"):
            # Keep the subscription's auto-transaction, but with the real charge
            q.update_transaction(
                row["merge_transaction_id"],
                amount=row["amount"],
                date=row["date"],
                notes=f"Monto real según extracto {data['bank']}",
            )
            merged += 1

        elif action == "import":
            category_id = row.get("category_id")
            if not category_id:
                misc_id = misc_id or q.get_or_create_misc_category()
                category_id = misc_id
            key = row.get("merchant_key") or merchant_key(row["description"])
            to_insert.append({
                "user_id":               data["user_id"],
                "date":                  row["date"],
                "category_id":           category_id,
                "subcategory_id":        row.get("subcategory_id"),
                "description":           row.get("display_name") or pretty_name(key),
                "amount":                row["amount"],
                "type":                  "income" if row.get("is_credit") else "expense",
                "notes":                 row.get("notes"),
                "import_id":             imp["id"],
                "external_ref":          row.get("external_ref"),
                "statement_description": row["description"],
                "suggestion_source":     row.get("suggestion_source"),
                "subscription_id":       row.get("subscription_id"),
                # A subscription charge already has its name/category → nothing to review
                "needs_review":          not row.get("subscription_id"),
            })
            if row.get("suggestion_source") == "ai" and not is_generic(key):
                ai_rules.append({
                    "pattern":        key,
                    "display_name":   row.get("display_name"),
                    "category_id":    category_id,
                    "subcategory_id": row.get("subcategory_id"),
                })

        # Remember how this subscription appears in the statement (asked only once)
        if row.get("link_subscription") and row.get("subscription_id") and action in ("merge", "import"):
            q.update_subscription(
                row["subscription_id"],
                statement_match=row.get("merchant_key") or merchant_key(row["description"]),
            )

    inserted = q.insert_transactions(to_insert)
    try:
        q.save_ai_rules(ai_rules)
    # Rules are a nice-to-have cache; never fail an import that already saved its rows
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not save AI merchant rules: %s", exc)

    return q.update_statement_import(
        imp["id"],
        rows_imported=len(inserted),
        rows_merged=merged,
        rows_skipped=max(data["rows_in_file"] - len(inserted) - merged, 0),
    )


# ══════════════════════════════════════════════════════════════════════════════
# 3. REVIEW ("categorizar") + LEARNING
# ══════════════════════════════════════════════════════════════════════════════

_EDITABLE = ("description", "category_id", "subcategory_id")


def review_transactions(items: list[dict]) -> list[dict]:
    """Confirm imported transactions (optionally changing name/category) and learn from them.

    items: [{"id", "description"?, "category_id"?, "subcategory_id"?}]
    Items without changes are confirmed in a single bulk request.
    """
    unchanged = [i["id"] for i in items if not any(k in i for k in _EDITABLE)]
    updated = q.mark_transactions_reviewed(unchanged)
    for item in items:
        fields = {k: item[k] for k in _EDITABLE if k in item}
        if fields:
            updated.append(q.update_transaction(item["id"], needs_review=False, **fields))
    learn_from_transactions(updated)
    return updated


def learn_from_transactions(txns: list[dict]) -> None:
    """Turn the user's confirmed name/category for imported rows into USER rules."""
    rules = []
    for t in txns:
        raw = t.get("statement_description")
        if not raw or not t.get("category_id"):
            continue
        key = merchant_key(raw)
        if is_generic(key):
            continue
        rules.append({
            "pattern":        key,
            "display_name":   t.get("description"),
            "category_id":    t["category_id"],
            "subcategory_id": t.get("subcategory_id"),
        })
    q.save_user_rules(rules)


def after_manual_edit(updated: dict, changed_fields: set[str]) -> dict:
    """Hook for the generic transaction editor (TxnForm): editing an imported
    transaction's category counts as reviewing it."""
    if not updated.get("statement_description") or "category_id" not in changed_fields:
        return updated
    if updated.get("needs_review"):
        updated = q.mark_transactions_reviewed([updated["id"]])[0]
    learn_from_transactions([updated])
    return updated
