"""
db/queries.py — All Supabase database queries, centralized.

Every function returns plain Python dicts/lists so the API layer
(api/routes/) can serialize them directly to JSON via Pydantic models.

SECURITY — every query is filtered by the request's Scope (db/scope.py):
  _by_household(q)        → rows of the user's group (categories, merchant rules)
  _by_owner(q)            → rows of a person the user can see (budget, income, primas...)
  _by_household_owner(q)  → group rows that are either shared (user_id NULL) or
                            belong to someone visible (transactions, debts, subscriptions...)
  _ensure_*()             → before updating/deleting by id, prove the row is in scope
Only the AUTH section at the bottom runs without a scope (login happens before it).

Sections:
  - Users
  - Categories + Subcategories
  - Budget + Budget History
  - Transactions
  - Debts + Debt Payments + Debt Disbursements (retanqueos)
  - Statement imports + Merchant rules (bank statement importer)
  - Auth + Households (unscoped: login, registration, group management)
"""

from __future__ import annotations

import calendar
import logging
from datetime import date as _date_cls
from typing import Optional

from postgrest.exceptions import APIError

from db.client import get_supabase
from db.scope import NotAllowed, NotFoundInScope, current_scope

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sb():
    return get_supabase()


# ── Scope filters (see module docstring) ──────────────────────────────────────

def _hh() -> str:
    return current_scope().household_id


def _visible() -> list[str]:
    return list(current_scope().visible_user_ids)


def _by_household(q):
    return q.eq("household_id", _hh())


def _by_owner(q):
    return q.in_("user_id", _visible())


def _by_household_owner(q):
    ids = ",".join(_visible())
    return q.eq("household_id", _hh()).or_(f"user_id.is.null,user_id.in.({ids})")


def _ensure(table: str, row_id: str, scope_filter, columns: str = "*") -> dict:
    """Fetch a row by id only if it's inside the scope; otherwise NotFoundInScope."""
    rows = scope_filter(_sb().table(table).select(columns).eq("id", row_id)).execute().data
    if not rows:
        raise NotFoundInScope()
    return rows[0]


def _ensure_user(user_id: Optional[str], allow_shared: bool = False) -> None:
    """The user can only create/assign data for people they can see.
    allow_shared: None means "compartido con el grupo" (debts, subscriptions...)."""
    if user_id is None and allow_shared:
        return
    if not current_scope().can_see(user_id):
        raise NotAllowed("No puedes registrar información a nombre de esta persona.")


def _ensure_category(category_id: Optional[str]) -> None:
    if category_id:
        _ensure("categories", category_id, _by_household, "id")


def _ensure_subcategory(subcategory_id: Optional[str]) -> dict | None:
    """A subcategory is in scope when its parent category is."""
    if not subcategory_id:
        return None
    rows = _sb().table("subcategories").select("*").eq("id", subcategory_id).execute().data
    if not rows:
        raise NotFoundInScope()
    _ensure_category(rows[0]["category_id"])
    return rows[0]


def _get_or_create_named_category(name: str, defaults: dict) -> str:
    """UUID of a system category ("Ingresos", "Suscripciones"...) in the user's
    group, creating it the first time it's needed."""
    sb  = _sb()
    res = _by_household(sb.table("categories").select("id").eq("name", name)).limit(1).execute()
    if res.data:
        return res.data[0]["id"]
    return sb.table("categories").insert({
        "name": name, "household_id": _hh(), "is_active": True, **defaults,
    }).execute().data[0]["id"]


# Columns of `users` that are safe to send to the browser (never password_hash)
USER_PUBLIC_FIELDS = "id, name, color, avatar, username, role, household_id, created_at"


# ══════════════════════════════════════════════════════════════════════════════
# USERS
# ══════════════════════════════════════════════════════════════════════════════

def get_users() -> list[dict]:
    """Members of the current user's group (names only — data visibility is separate)."""
    return _by_household(_sb().table("users").select(USER_PUBLIC_FIELDS)).order("name").execute().data


def get_user(user_id: str) -> dict | None:
    rows = _by_household(_sb().table("users").select(USER_PUBLIC_FIELDS).eq("id", user_id)).execute().data
    return rows[0] if rows else None


# ══════════════════════════════════════════════════════════════════════════════
# CATEGORIES
# ══════════════════════════════════════════════════════════════════════════════

def get_categories(include_inactive: bool = False) -> list[dict]:
    """
    All categories ordered by sort_order, with their subcategories.
    By default returns only active categories (is_active = true).
    Pass include_inactive=True to get everything (used by AppContext for display).
    """
    q = _by_household(_sb().table("categories").select("*, subcategories(*)")).order("sort_order")
    if not include_inactive:
        q = q.eq("is_active", True)
    cats = q.execute().data
    # Filter inactive subcategories when not requested
    if not include_inactive:
        for cat in cats:
            cat["subcategories"] = [s for s in (cat.get("subcategories") or []) if s.get("is_active", True)]
    return cats


def get_category(category_id: str) -> dict | None:
    return _ensure("categories", category_id, _by_household, "*, subcategories(*)")


def create_category(name: str, icon: str, color: str, type_: str, sort_order: int = 0) -> dict:
    res = _sb().table("categories").insert({
        "household_id": _hh(),
        "name": name,
        "icon": icon,
        "color": color,
        "type": type_,
        "sort_order": sort_order,
    }).execute()
    return res.data[0]


def update_category(category_id: str, **fields) -> dict:
    _ensure_category(category_id)
    res = _sb().table("categories").update(fields).eq("id", category_id).execute()
    return res.data[0]


def delete_category(category_id: str) -> None:
    # Soft delete: mark inactive so existing transactions keep their category reference.
    _ensure_category(category_id)
    _sb().table("categories").update({"is_active": False}).eq("id", category_id).execute()


# ── Subcategories ─────────────────────────────────────────────────────────────

def create_subcategory(category_id: str, name: str, icon: str = "📦", sort_order: int = 0) -> dict:
    _ensure_category(category_id)
    res = _sb().table("subcategories").insert({
        "category_id": category_id,
        "name": name,
        "icon": icon,
        "sort_order": sort_order,
    }).execute()
    return res.data[0]


def update_subcategory(subcategory_id: str, **fields) -> dict:
    _ensure_subcategory(subcategory_id)
    res = _sb().table("subcategories").update(fields).eq("id", subcategory_id).execute()
    return res.data[0]


def delete_subcategory(subcategory_id: str) -> None:
    # Soft delete: existing transactions that reference this subcategory keep their link.
    _ensure_subcategory(subcategory_id)
    _sb().table("subcategories").update({"is_active": False}).eq("id", subcategory_id).execute()


# ══════════════════════════════════════════════════════════════════════════════
# BUDGET
# ══════════════════════════════════════════════════════════════════════════════

def get_budget(year: int, month: int, user_id: Optional[str] = None) -> list[dict]:
    """Return effective budget for the given month using carry-forward semantics.

    The budget is conceptually annual — the user sets it once and it applies until
    they explicitly change it (e.g. after a raise). Rules:

    For each (category_id, user_id) pair:
    1. Prefer the entry with the highest month <= requested month.
       This is the most recent budget decision at or before the viewed month.
    2. If no entry exists on or before the requested month (e.g. viewing January
       when the budget was first set in May), fall back to the earliest entry in
       the year so the view is never empty.

    Examples with a budget set in May and updated in September:
      Jan: no prior entry → falls back to May  (earliest)
      May: exact match   → May
      Jun: highest ≤ 6   → May   (carries forward)
      Sep: exact match   → Sep
      Dec: highest ≤ 12  → Sep   (carries forward)
    """
    from collections import defaultdict

    q = _by_owner(_sb().table("budget").select(
        "*, categories(id, name, icon, color, type)"
    )).eq("year", year)
    if user_id:
        q = q.eq("user_id", user_id)
    all_rows = q.execute().data

    # Group by (category_id, user_id)
    groups: dict[tuple, list] = defaultdict(list)
    for row in all_rows:
        key = (row["category_id"], row.get("user_id"))
        groups[key].append(row)

    effective = []
    for rows in groups.values():
        # Most recent entry at or before the requested month (carry-forward)
        prior = [r for r in rows if r["month"] <= month]
        if prior:
            effective.append(max(prior, key=lambda r: r["month"]))
        else:
            # Budget was set after this month — show the earliest available entry
            # so the view is never blank (common when viewing January before any entry)
            effective.append(min(rows, key=lambda r: r["month"]))

    return effective


def upsert_budget(category_id: str, user_id: str, year: int, month: int,
                  amount: int, reason: Optional[str] = None) -> dict:
    """
    Create or update a budget entry. Records the change in budget_history.
    """
    _ensure_user(user_id)
    _ensure_category(category_id)
    sb = _sb()

    # Check for existing entry
    existing = sb.table("budget").select("*") \
        .eq("category_id", category_id) \
        .eq("user_id", user_id) \
        .eq("year", year) \
        .eq("month", month) \
        .execute().data

    if existing:
        old_amount = existing[0]["amount"]
        budget_id  = existing[0]["id"]
        res = sb.table("budget").update({"amount": amount}).eq("id", budget_id).execute()
        entry = res.data[0]
    else:
        old_amount = None
        res = sb.table("budget").insert({
            "category_id": category_id,
            "user_id":     user_id,
            "year":        year,
            "month":       month,
            "amount":      amount,
        }).execute()
        entry = res.data[0]
        budget_id = entry["id"]

    # Log the change
    sb.table("budget_history").insert({
        "budget_id":   budget_id,
        "category_id": category_id,
        "user_id":     user_id,
        "year":        year,
        "month":       month,
        "old_amount":  old_amount,
        "new_amount":  amount,
        "reason":      reason,
    }).execute()

    return entry


def delete_budget(budget_id: str) -> None:
    _ensure("budget", budget_id, _by_owner, "id")
    _sb().table("budget").delete().eq("id", budget_id).execute()


def get_budget_history(category_id: str, user_id: str) -> list[dict]:
    """Audit log for a specific user+category combination."""
    _ensure_user(user_id)
    res = _sb().table("budget_history") \
        .select("*") \
        .eq("category_id", category_id) \
        .eq("user_id", user_id) \
        .order("changed_at", desc=True) \
        .execute()
    return res.data


# ══════════════════════════════════════════════════════════════════════════════
# TRANSACTIONS
# ══════════════════════════════════════════════════════════════════════════════

def get_transactions(
    user_id:     Optional[str] = None,
    year:        Optional[int] = None,
    month:       Optional[int] = None,
    category_id: Optional[str] = None,
) -> list[dict]:
    q = _by_household_owner(_sb().table("transactions").select(
        "*, users(id, name, color, avatar), "
        "categories(id, name, icon, color), "
        "subcategories(id, name)"
    )).order("date", desc=True)

    if user_id:
        q = q.eq("user_id", user_id)
    if category_id:
        q = q.eq("category_id", category_id)
    if year and month:
        import datetime
        first = datetime.date(year, month, 1)
        last  = datetime.date(year, month + 1, 1) if month < 12 else datetime.date(year + 1, 1, 1)
        q = q.gte("date", str(first)).lt("date", str(last))
    elif year:
        q = q.gte("date", f"{year}-01-01").lte("date", f"{year}-12-31")

    return q.execute().data


def create_transaction(
    user_id:        str,
    date:           str,
    category_id:    str,
    description:    str,
    amount:         int,
    type_:          str,
    subcategory_id: Optional[str] = None,
    notes:          Optional[str] = None,
    debt_id:        Optional[str] = None,
) -> dict:
    _ensure_user(user_id)
    _ensure_category(category_id)
    _ensure_subcategory(subcategory_id)
    if debt_id:
        _ensure("debts", debt_id, _by_household_owner, "id")
    sb  = _sb()
    res = sb.table("transactions").insert({
        "user_id":        user_id,
        "date":           date,
        "category_id":    category_id,
        "subcategory_id": subcategory_id,
        "description":    description,
        "amount":         amount,
        "type":           type_,
        "notes":          notes,
        "debt_id":        debt_id,
    }).execute()
    tx = res.data[0]

    # When a transaction is linked to a debt, auto-create the matching debt_payment
    # so the debt balance updates immediately. All manual extra payments = full capital.
    if debt_id and type_ == "expense":
        sb.table("debt_payments").insert({
            "debt_id":        debt_id,
            "amount":         amount,
            "capital_amount": amount,   # extra payments go entirely to capital
            "date":           date,
            "description":    description,
            "paid_by":        user_id,
            "transaction_id": tx["id"],
            "payment_type":   "manual",
        }).execute()
        # Auto-mark debt as paid if balance reaches zero
        debt = get_debt(debt_id)
        if debt and debt["pending_amount"] == 0:
            sb.table("debts").update({"status": "paid"}).eq("id", debt_id).execute()

    return tx


def update_transaction(transaction_id: str, **fields) -> dict:
    _ensure("transactions", transaction_id, _by_household_owner, "id")
    if "user_id" in fields:
        _ensure_user(fields["user_id"])
    _ensure_category(fields.get("category_id"))
    _ensure_subcategory(fields.get("subcategory_id"))
    res = _sb().table("transactions").update(fields).eq("id", transaction_id).execute()
    return res.data[0]


def delete_transaction(transaction_id: str) -> None:
    _ensure("transactions", transaction_id, _by_household_owner, "id")
    _sb().table("transactions").delete().eq("id", transaction_id).execute()


def migrate_category_transactions(
    from_category_id: str,
    to_category_id: str,
    to_subcategory_id: Optional[str] = None,
) -> int:
    """
    Reassign every transaction that belongs to from_category_id to to_category_id.
    Also sets subcategory_id (None clears it). Returns the number of rows updated.
    This operates across ALL time, not just the current year.
    """
    _ensure_category(from_category_id)
    _ensure_category(to_category_id)
    _ensure_subcategory(to_subcategory_id)
    # Categories belong to the group, so this moves every member's transactions
    # of that category (only a count is returned — nobody's data is exposed).
    res = (
        _sb()
        .table("transactions")
        .update({"category_id": to_category_id, "subcategory_id": to_subcategory_id})
        .eq("category_id", from_category_id)
        .execute()
    )
    return len(res.data)


# ══════════════════════════════════════════════════════════════════════════════
# DEBTS
# ══════════════════════════════════════════════════════════════════════════════

def _compute_debt_stats(debt: dict) -> dict:
    """
    Enrich a debt dict with computed financial stats:
      total_disbursed     — sum of all "retanqueos" (extra money borrowed later)
      current_total       — original total_amount + total_disbursed
      pending_amount      — remaining capital balance
      total_capital_paid  — historical + tracked capital
      total_interest_paid — historical + tracked interest
      total_paid          — total money actually paid out of pocket
    Uses capital_amount from each payment if available; falls back to amount.
    """
    payments          = debt.get("debt_payments") or []
    disbursements     = debt.get("debt_disbursements") or []
    hist_cap          = debt.get("historical_capital_paid")  or 0
    hist_int          = debt.get("historical_interest_paid") or 0

    tracked_capital   = sum(p.get("capital_amount") or p["amount"] for p in payments)
    tracked_interest  = sum(p.get("interest_amount") or 0            for p in payments)
    tracked_total     = sum(p["amount"]                               for p in payments)

    total_capital     = hist_cap + tracked_capital
    total_interest    = hist_int + tracked_interest
    total_paid        = hist_cap + hist_int + tracked_total

    # A "retanqueo" increases the principal: the original total_amount stays
    # untouched (historical record) and each disbursement is added on top.
    total_disbursed   = sum(d["amount"] for d in disbursements)
    current_total     = debt["total_amount"] + total_disbursed

    debt["total_disbursed"]     = total_disbursed
    debt["current_total"]       = current_total
    debt["pending_amount"]      = max(current_total - total_capital, 0)
    debt["total_capital_paid"]  = total_capital
    debt["total_interest_paid"] = total_interest
    debt["total_paid"]          = total_paid
    return debt


def _get_or_create_debts_category() -> str:
    """Returns the UUID of 'Finanzas y deudas' in the user's group, creating it if absent."""
    return _get_or_create_named_category(
        "Finanzas y deudas", {"icon": "💳", "color": "#dc2626", "type": "fixed", "sort_order": 12},
    )


def _attach_disbursements(debts: list[dict]) -> list[dict]:
    """
    Load each debt's retanqueos (debt_disbursements) with a SEPARATE query and
    attach them as debt["debt_disbursements"].

    WHY NOT EMBED THEM in the debts select (`debts.select("*, debt_disbursements(*)")`)?
    PostgREST embedding requires the debt_id foreign key to exist AND to be in
    PostgREST's schema cache, plus table grants for the API role. If any of those
    is off (cache not reloaded after the migration, FK missing, missing GRANT),
    the WHOLE debts query fails — which made every debt vanish from the app.
    A plain filtered query needs none of that, and if it still fails we log it
    and carry on with no retanqueos instead of taking the debts page down.
    """
    for debt in debts:
        debt["debt_disbursements"] = []
    if not debts:
        return debts
    try:
        rows = _sb().table("debt_disbursements").select("*") \
            .in_("debt_id", [d["id"] for d in debts]).execute().data
    except Exception as exc:  # postgrest APIError, network errors, etc.
        logger.warning("Could not load debt_disbursements — showing debts without them: %s", exc)
        return debts
    by_debt: dict[str, list] = {}
    for row in rows:
        by_debt.setdefault(row["debt_id"], []).append(row)
    for debt in debts:
        debt["debt_disbursements"] = by_debt.get(debt["id"], [])
    return debts


def get_debts(user_id: Optional[str] = None) -> list[dict]:
    """Returns debts with payments and computed financial stats."""
    q = _by_household_owner(_sb().table("debts").select(
        "*, debt_payments(*), users(id, name, color, avatar)"
    )).order("created_at", desc=True)

    if user_id:
        q = q.or_(f"user_id.eq.{user_id},user_id.is.null")

    debts = _attach_disbursements(q.execute().data)
    for debt in debts:
        _compute_debt_stats(debt)
    return debts


def get_debt(debt_id: str) -> dict | None:
    rows = _by_household_owner(_sb().table("debts")
        .select("*, debt_payments(*), users(id, name, color, avatar)")
        .eq("id", debt_id)).execute().data
    if not rows:
        return None
    _attach_disbursements(rows)
    return _compute_debt_stats(rows[0])


def create_debt(
    name:                    str,
    total_amount:            int,
    user_id:                 Optional[str]   = None,
    description:             Optional[str]   = None,
    color:                   str             = "#dc2626",
    due_date:                Optional[str]   = None,
    installment_amount:       Optional[int]   = None,
    installment_amount_2:     Optional[int]   = None,
    annual_rate:              Optional[float] = None,
    payment_day:              Optional[int]   = None,
    payment_day_2:            Optional[int]   = None,
    auto_pay:                 bool            = False,
    historical_capital_paid:  int             = 0,
    historical_interest_paid: int             = 0,
) -> dict:
    _ensure_user(user_id, allow_shared=True)
    sb  = _sb()
    # Build the row dict with required fields always present.
    # Optional nullable columns are only included when they have a value —
    # this prevents PostgREST PGRST204 errors if a column migration hasn't
    # been run yet in a given Supabase project.
    row: dict = {
        "household_id":             _hh(),
        "name":                     name,
        "total_amount":             total_amount,
        "color":                    color,
        "auto_pay":                 auto_pay,
        "historical_capital_paid":  historical_capital_paid,
        "historical_interest_paid": historical_interest_paid,
    }
    if user_id is not None:              row["user_id"]              = user_id
    if description is not None:          row["description"]          = description
    if due_date is not None:             row["due_date"]             = due_date
    if installment_amount is not None:   row["installment_amount"]   = installment_amount
    if installment_amount_2 is not None: row["installment_amount_2"] = installment_amount_2
    if annual_rate is not None:          row["annual_rate"]          = annual_rate
    if payment_day is not None:          row["payment_day"]          = payment_day
    if payment_day_2 is not None:        row["payment_day_2"]        = payment_day_2

    res  = sb.table("debts").insert(row).execute()
    debt = res.data[0]

    # Auto-create a subcategory under "Finanzas y deudas" so this debt appears
    # as a selectable option in the transaction form.
    cat_id  = _get_or_create_debts_category()
    sub_res = sb.table("subcategories").insert({
        "category_id": cat_id,
        "name":        name,
        "icon":        "💳",
        "sort_order":  0,
    }).execute()
    sub_id  = sub_res.data[0]["id"]
    sb.table("debts").update({"subcategory_id": sub_id}).eq("id", debt["id"]).execute()
    debt["subcategory_id"] = sub_id

    return debt


def update_debt(debt_id: str, **fields) -> dict:
    _ensure("debts", debt_id, _by_household_owner, "id")
    if "user_id" in fields:
        _ensure_user(fields["user_id"], allow_shared=True)
    # If name changed, keep the linked subcategory in sync
    sb = _sb()
    if "name" in fields:
        debt_row = sb.table("debts").select("subcategory_id").eq("id", debt_id).single().execute()
        sub_id   = debt_row.data.get("subcategory_id") if debt_row.data else None
        if sub_id:
            sb.table("subcategories").update({"name": fields["name"]}).eq("id", sub_id).execute()
    sb.table("debts").update(fields).eq("id", debt_id).execute()
    return get_debt(debt_id)


def delete_debt(debt_id: str) -> None:
    _ensure("debts", debt_id, _by_household_owner, "id")
    sb = _sb()
    # Soft-deactivate the linked subcategory so historical transactions keep it
    debt_row = sb.table("debts").select("subcategory_id").eq("id", debt_id).single().execute()
    sub_id   = debt_row.data.get("subcategory_id") if debt_row.data else None
    if sub_id:
        sb.table("subcategories").update({"is_active": False}).eq("id", sub_id).execute()
    sb.table("debts").delete().eq("id", debt_id).execute()


# ── Debt payments ─────────────────────────────────────────────────────────────

def create_debt_payment(
    debt_id:        str,
    amount:         int,
    date:           str,
    paid_by:        Optional[str]   = None,
    description:    Optional[str]   = None,
    notes:          Optional[str]   = None,
    capital_amount: Optional[int]   = None,
    interest_amount:Optional[int]   = None,
    transaction_id: Optional[str]   = None,
    payment_type:   str             = "manual",
) -> dict:
    _ensure("debts", debt_id, _by_household_owner, "id")
    if paid_by:
        _ensure_user(paid_by)
    sb  = _sb()

    # For manual payments (no pre-existing transaction), create a matching expense
    # transaction so the abono appears in the main transactions list and Dashboard totals.
    # Auto-pay installments already pass transaction_id, so we skip them.
    tx_id = transaction_id
    if paid_by and tx_id is None:
        debt_info = sb.table("debts").select("name, subcategory_id") \
            .eq("id", debt_id).single().execute().data
        if debt_info:
            sub_id = debt_info.get("subcategory_id")
            if sub_id:
                sub_res = sb.table("subcategories").select("category_id") \
                    .eq("id", sub_id).single().execute()
                cat_id = sub_res.data["category_id"] if sub_res.data else _get_or_create_debts_category()
            else:
                cat_id = _get_or_create_debts_category()

            tx_res = sb.table("transactions").insert({
                "user_id":        paid_by,
                "date":           date,
                "category_id":    cat_id,
                "subcategory_id": sub_id,
                "description":    description or f"Abono — {debt_info['name']}",
                "amount":         amount,
                "type":           "expense",
                "debt_id":        debt_id,
                "notes":          notes,
            }).execute()
            tx_id = tx_res.data[0]["id"]

    res = sb.table("debt_payments").insert({
        "debt_id":        debt_id,
        "amount":         amount,
        "date":           date,
        "paid_by":        paid_by,
        "description":    description,
        "notes":          notes,
        "capital_amount": capital_amount,
        "interest_amount":interest_amount,
        "transaction_id": tx_id,
        "payment_type":   payment_type,
    }).execute()
    payment = res.data[0]

    # Auto-mark debt as paid when balance reaches zero
    debt = get_debt(debt_id)
    if debt and debt["pending_amount"] == 0:
        sb.table("debts").update({"status": "paid"}).eq("id", debt_id).execute()

    return payment


# ── Debt disbursements ("retanqueos") ────────────────────────────────────────
# A retanqueo is new money borrowed on top of an existing debt (e.g. asking mom
# for more on the same loan). It increases the pending balance instead of
# creating a separate debt, so payments, projections and history stay together.
#
# It ALSO creates an income transaction for that month: the borrowed money comes
# in and is then spent (those expenses are registered), so without the matching
# income the month's "ingresos − gastos" would look artificially negative.
#
# The income goes to its own "Préstamos recibidos" category — NOT "Ingresos":
# generate_income_transactions() skips the monthly salary when an income already
# exists in "Ingresos" that month, so a retanqueo there would hide the salary.
# It also does NOT set transactions.debt_id: that field means "payment to this
# debt" and the installment logic looks transactions up by it.

def _get_or_create_loans_received_category() -> str:
    """UUID of the 'Préstamos recibidos' category (income from retanqueos)."""
    return _get_or_create_named_category(
        "Préstamos recibidos", {"icon": "🏦", "color": "#0ea5e9", "type": "variable", "sort_order": 1},
    )


def _record_disbursement_income(disbursement: dict, debt: dict | None) -> str | None:
    """Create the income transaction for a retanqueo and link it. Returns its id.

    Order matters: income_recorded is set FIRST — if the 014 migration hasn't
    been run that update fails and nothing is created (no orphan transaction).
    """
    sb = _sb()
    sb.table("debt_disbursements").update({"income_recorded": True}) \
        .eq("id", disbursement["id"]).execute()

    debt = debt or {}
    # Who received the money: the person chosen in the form → debt owner → whoever registers it
    user_id = disbursement.get("received_by") or debt.get("user_id") or current_scope().user_id
    if not user_id:
        return None

    debt_name = debt.get("name") or "crédito"
    txn = sb.table("transactions").insert({
        "user_id":     user_id,
        "date":        disbursement["date"],
        "category_id": _get_or_create_loans_received_category(),
        "description": f"Retanqueo · {debt_name}",
        "amount":      disbursement["amount"],
        "type":        "income",
        "notes":       disbursement.get("description") or disbursement.get("notes")
                       or f"Dinero recibido por retanqueo de {debt_name}",
    }).execute().data[0]

    sb.table("debt_disbursements").update({"transaction_id": txn["id"]}) \
        .eq("id", disbursement["id"]).execute()
    return txn["id"]


def record_missing_disbursement_income() -> int:
    """Backfill: create the income transaction for retanqueos registered before
    this feature existed (income_recorded = false). Idempotent; returns how many."""
    sb = _sb()
    # Only retanqueos of debts this user can see
    debts = {d["id"]: d for d in
             _by_household_owner(sb.table("debts").select("id, name, user_id")).execute().data}
    if not debts:
        return 0
    pending = sb.table("debt_disbursements").select("*").eq("income_recorded", False) \
        .in_("debt_id", list(debts)).execute().data
    if not pending:
        return 0
    for disb in pending:
        _record_disbursement_income(disb, debts.get(disb["debt_id"]))
    return len(pending)


def create_debt_disbursement(
    debt_id:     str,
    amount:      int,
    date:        str,
    received_by: Optional[str] = None,
    description: Optional[str] = None,
    notes:       Optional[str] = None,
) -> dict:
    _ensure("debts", debt_id, _by_household_owner, "id")
    if received_by:
        _ensure_user(received_by)
    sb  = _sb()
    res = sb.table("debt_disbursements").insert({
        "debt_id":     debt_id,
        "amount":      amount,
        "date":        date,
        "received_by": received_by,
        "description": description,
        "notes":       notes,
    }).execute()

    disbursement = res.data[0]

    # The balance just went up, so a debt previously marked as paid is active again.
    sb.table("debts").update({"status": "active"}).eq("id", debt_id).execute()

    # Money received → income of the month (see section comment above)
    try:
        debt = sb.table("debts").select("id, name, user_id").eq("id", debt_id).execute().data  # scope checked above
        disbursement["transaction_id"] = _record_disbursement_income(disbursement, debt[0] if debt else None)
    except APIError as exc:
        # Most likely migration 014 is missing: keep the retanqueo, skip the income
        logger.warning("Retanqueo saved without income transaction (run migration 014?): %s", exc.message)
    return disbursement


def delete_debt_disbursement(disbursement_id: str) -> None:
    sb = _sb()
    # "*" instead of naming transaction_id: works even before migration 014
    rows = sb.table("debt_disbursements").select("*").eq("id", disbursement_id).execute().data
    if not rows:
        raise NotFoundInScope()
    row = rows[0]
    _ensure("debts", row["debt_id"], _by_household_owner, "id")
    sb.table("debt_disbursements").delete().eq("id", disbursement_id).execute()

    # The retanqueo's income transaction goes with it
    if row.get("transaction_id"):
        sb.table("transactions").delete().eq("id", row["transaction_id"]).execute()

    # Removing a retanqueo lowers the balance — it may now be fully paid.
    debt = get_debt(row["debt_id"])
    if debt and debt["pending_amount"] == 0:
        sb.table("debts").update({"status": "paid"}).eq("id", row["debt_id"]).execute()


# ── Debt installment auto-processing ─────────────────────────────────────────

def _installment_split(balance: int, installment: int, annual_rate) -> tuple[int, int]:
    """
    Split one installment into (capital, interest) given the current balance.
    annual_rate is an effective annual rate (EA %); None or 0 → all capital.
    """
    if annual_rate and annual_rate > 0 and installment > 0:
        monthly_rate = (1 + annual_rate / 100) ** (1 / 12) - 1
        interest_amt = round(balance * monthly_rate)
        capital_amt  = max(min(installment - interest_amt, balance), 0)
    else:
        interest_amt = 0
        capital_amt  = min(installment or balance, balance)
    return capital_amt, interest_amt


def _find_installment_transaction(sb, debt_id: str, pay_date) -> dict | None:
    """
    Find the auto-installment transaction for this debt on pay_date, if any.

    Both auto installments and manual abonos create transactions with debt_id
    set, so we tell them apart by linkage: a manual abono's transaction is
    always referenced by a debt_payment, while an installment that hasn't
    reached its date yet is a pending transaction with no debt_payment.
    """
    txs = sb.table("transactions").select("id, is_pending") \
        .eq("debt_id", debt_id).eq("date", str(pay_date)).execute().data
    if not txs:
        return None
    linked = sb.table("debt_payments").select("transaction_id") \
        .eq("debt_id", debt_id).in_("transaction_id", [t["id"] for t in txs]).execute().data
    linked_ids = {p["transaction_id"] for p in linked}
    orphans = [t for t in txs if t["id"] not in linked_ids]
    return orphans[0] if orphans else None


def _process_single_installment(
    sb, debt: dict, pay_date, installment: int, annual_rate, months_es: list, today
) -> bool:
    """
    Handles ONE installment date of an auto-pay debt. Two separate things happen,
    on purpose, at different moments:

      1. Budget side (from day 1 of the month): an expense TRANSACTION exists for
         the installment. Before pay_date it is created with is_pending=True, so
         "cuánto me queda del presupuesto" already accounts for it.
      2. Debt side (only once pay_date arrives): the DEBT_PAYMENT is recorded,
         lowering the debt balance, and the transaction is confirmed
         (is_pending=False) with the real capital/interest amount.

    This way the debt view shows each payment on its real date, while the budget
    treats it as a committed fixed cost all month long.

    Idempotent. Returns True when something new was created or confirmed.
    """
    # Already paid on this date → nothing to do
    existing = sb.table("debt_payments") \
        .select("id") \
        .eq("debt_id", debt["id"]) \
        .eq("date", str(pay_date)) \
        .eq("payment_type", "auto") \
        .execute()
    if existing.data:
        return False

    # Re-fetch current balance so the second payment of the month uses the
    # updated balance after the first one was applied.
    fresh = sb.table("debts") \
        .select("*, debt_payments(amount, capital_amount, date)") \
        .eq("id", debt["id"]).single().execute()  # debt already comes from a scoped query
    if not fresh.data:
        return False
    _attach_disbursements([fresh.data])
    _compute_debt_stats(fresh.data)
    balance = fresh.data["pending_amount"]
    if balance <= 0:
        return False

    capital_amt, interest_amt = _installment_split(balance, installment, annual_rate)
    total_amt = capital_amt + interest_amt
    month     = pay_date.month
    year      = pay_date.year
    is_future = pay_date > today

    # ── 1. Budget side: make sure the installment transaction exists ─────────
    # Only possible when the debt has an owner + subcategory (needed for the
    # transaction's user and category).
    tx      = _find_installment_transaction(sb, debt["id"], pay_date)
    tx_id   = tx["id"] if tx else None
    changed = False
    sub_id  = debt.get("subcategory_id")
    owner   = debt.get("user_id")
    if tx_id is None and sub_id and owner:
        sub_res = sb.table("subcategories").select("category_id") \
            .eq("id", sub_id).single().execute()
        cat_id  = sub_res.data["category_id"] if sub_res.data else _get_or_create_debts_category()
        tx_res  = sb.table("transactions").insert({
            "user_id":        owner,
            "date":           str(pay_date),
            "category_id":    cat_id,
            "subcategory_id": sub_id,
            "description":    f"Cuota {debt['name']} — {months_es[month-1]} {year}",
            "amount":         total_amt,
            "type":           "expense",
            "debt_id":        debt["id"],
            "is_pending":     is_future,
        }).execute()
        tx_id   = tx_res.data[0]["id"]
        changed = True

    if is_future:
        # Debt side waits for the real payment date
        return changed

    # ── 2. Debt side: the date arrived → record the payment ───────────────────
    if tx_id:
        # Confirm the (possibly pending) transaction with the exact amount,
        # which may differ slightly from the day-1 estimate on interest.
        sb.table("transactions").update({"amount": total_amt, "is_pending": False}) \
            .eq("id", tx_id).execute()

    sb.table("debt_payments").insert({
        "debt_id":         debt["id"],
        "amount":          total_amt,
        "capital_amount":  capital_amt,
        "interest_amount": interest_amt if interest_amt > 0 else None,
        "date":            str(pay_date),
        "description":     f"Cuota automática {months_es[month-1]} {year}",
        "payment_type":    "auto",
        "transaction_id":  tx_id,
        "paid_by":         owner,
    }).execute()

    return True


def _undo_future_auto_payments(sb, today) -> None:
    """
    One-time self-healing for data created by an earlier version that recorded
    auto installments as paid on day 1, before their real date. Each such
    debt_payment is removed (restoring the debt balance) and its transaction is
    turned back into a pending one, so it still counts in the month's budget.
    The installment is then re-recorded on its real date by the normal flow.
    """
    debt_ids = [d["id"] for d in _by_household_owner(sb.table("debts").select("id")).execute().data]
    if not debt_ids:
        return
    future = sb.table("debt_payments").select("id, debt_id, transaction_id") \
        .eq("payment_type", "auto").gt("date", str(today)).in_("debt_id", debt_ids).execute().data
    for p in future:
        sb.table("debt_payments").delete().eq("id", p["id"]).execute()
        if p.get("transaction_id"):
            sb.table("transactions").update({"is_pending": True}) \
                .eq("id", p["transaction_id"]).execute()
        sb.table("debts").update({"status": "active"}).eq("id", p["debt_id"]).execute()


def _confirm_overdue_pending_installments(sb, today, months_es: list) -> int:
    """
    Catch-up: installment transactions left pending in a PREVIOUS month (e.g. the
    installment was on the 28th but the app wasn't opened again until the next
    month, which only processes the new month) get their debt_payment recorded now.
    """
    overdue = _by_household_owner(sb.table("transactions").select("debt_id, date")) \
        .eq("is_pending", True).not_.is_("debt_id", "null") \
        .lte("date", str(today)).execute().data
    confirmed = 0
    for tx in overdue:
        debt = get_debt(tx["debt_id"])
        if not debt or not debt.get("auto_pay"):
            continue
        pay_date = _date_cls.fromisoformat(tx["date"])
        # Pick the configured amount for that payment day (day 1 vs day 2)
        installment = debt.get("installment_amount") or 0
        if debt.get("payment_day_2") and pay_date.day == min(
            debt["payment_day_2"], calendar.monthrange(pay_date.year, pay_date.month)[1]
        ):
            installment = debt.get("installment_amount_2") or installment
        if _process_single_installment(
            sb, debt, pay_date, installment, debt.get("annual_rate"), months_es, today
        ):
            confirmed += 1
    return confirmed


def process_pending_debt_installments(year: int, month: int) -> int:
    """
    Idempotent: for each active debt with auto_pay=True, process all configured
    payment days in the month (see _process_single_installment):
      - installments whose date hasn't arrived → pending transaction only
        (counts in the budget from day 1, doesn't touch the debt balance)
      - installments whose date arrived → debt_payment recorded + transaction confirmed
    Supports two payment days (payment_day + payment_day_2) for bi-weekly debts.
    Returns the number of installments created or confirmed.
    """
    import calendar
    from datetime import date as _date

    sb      = _sb()
    today   = _date.today()
    created = 0

    months_es = ["Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"]

    current_month = _date(today.year, today.month, 1)
    payment_month = _date(year, month, 1)
    if payment_month > current_month:
        return 0  # Never process future months

    max_day = calendar.monthrange(year, month)[1]

    _undo_future_auto_payments(sb, today)
    created += _confirm_overdue_pending_installments(sb, today, months_es)

    # Active debts with auto_pay enabled
    debts = _by_household_owner(sb.table("debts").select(
        "*, debt_payments(amount, capital_amount, date)"
    )).eq("auto_pay", True).eq("status", "active").execute().data
    _attach_disbursements(debts)

    for debt in debts:
        _compute_debt_stats(debt)
        if debt["pending_amount"] <= 0:
            continue

        annual_rate = debt.get("annual_rate")  # None or 0 → interest-free

        # Build list of (day, installment_amount) pairs.
        # payment_day_2 uses installment_amount_2 when set, otherwise falls back
        # to the same installment_amount as the first payment.
        installment_1 = debt.get("installment_amount") or 0
        installment_2 = debt.get("installment_amount_2") or installment_1
        day_1 = debt.get("payment_day") or 1
        day_2 = debt.get("payment_day_2")

        day_installment_pairs = [(day_1, installment_1)]
        if day_2:
            day_installment_pairs.append((day_2, installment_2))

        # Clamp days to actual month length and deduplicate
        seen = set()
        deduped = []
        for (d, amt) in day_installment_pairs:
            d_clamped = min(d, max_day)
            if d_clamped not in seen:
                seen.add(d_clamped)
                deduped.append((d_clamped, amt))
        day_installment_pairs = sorted(deduped, key=lambda x: x[0])

        for day, installment in day_installment_pairs:
            pay_date = _date(year, month, day)
            if _process_single_installment(
                sb, debt, pay_date, installment, annual_rate, months_es, today
            ):
                created += 1

    return created


# ══════════════════════════════════════════════════════════════════════════════
# SUBSCRIPTIONS
# ══════════════════════════════════════════════════════════════════════════════

def _get_or_create_subscriptions_category() -> str:
    """Returns the UUID of the group's 'Suscripciones' category, creating it if needed.

    All subscription transactions are always assigned to this category so that
    the budget page can display an auto-calculated read-only budget for it.
    """
    return _get_or_create_named_category(
        "Suscripciones", {"icon": "🔄", "color": "#6366f1", "type": "fixed", "sort_order": 99},
    )


def get_subscriptions(user_id: Optional[str] = None, include_inactive: bool = False) -> list[dict]:
    q = (_by_household_owner(_sb().table("subscriptions")
         .select("*, users(id, name, color, avatar)"))
         .order("created_at"))
    if not include_inactive:
        q = q.eq("is_active", True)
    if user_id:
        q = q.eq("user_id", user_id)
    return q.execute().data


def create_subscription(
    name: str, amount: int, billing_day: int,
    category_id: Optional[str] = None,
    subcategory_id: Optional[str] = None,
    icon: str = "🔄", color: str = "#6366f1",
    user_id: Optional[str] = None,
    start_date: Optional[str] = None, notes: Optional[str] = None,
) -> dict:
    from datetime import date as _date
    _ensure_user(user_id, allow_shared=True)
    _ensure_category(category_id)
    _ensure_subcategory(subcategory_id)
    # If no category chosen, fall back to the dedicated "Suscripciones" category.
    resolved_category_id = category_id or _get_or_create_subscriptions_category()
    res = _sb().table("subscriptions").insert({
        "household_id":   _hh(),
        "name":           name,
        "amount":         amount,
        "category_id":    resolved_category_id,
        "subcategory_id": subcategory_id,
        "user_id":        user_id,
        "billing_day":    billing_day,
        "icon":           icon,
        "color":          color,
        "start_date":     start_date or str(_date.today()),
        "notes":          notes,
    }).execute()
    return res.data[0]


def update_subscription(subscription_id: str, **fields) -> dict:
    _ensure("subscriptions", subscription_id, _by_household_owner, "id")
    if "user_id" in fields:
        _ensure_user(fields["user_id"], allow_shared=True)
    _ensure_category(fields.get("category_id"))
    _ensure_subcategory(fields.get("subcategory_id"))
    res = _sb().table("subscriptions").update(fields).eq("id", subscription_id).execute()
    return res.data[0]


def cancel_subscription(subscription_id: str) -> dict:
    """Soft delete: marks inactive and records end_date for historical budget accuracy."""
    from datetime import date as _date
    _ensure("subscriptions", subscription_id, _by_household_owner, "id")
    res = _sb().table("subscriptions").update({
        "is_active": False,
        "end_date":  str(_date.today()),
    }).eq("id", subscription_id).execute()
    return res.data[0]


def process_pending_subscriptions(year: int, month: int) -> int:
    """
    For the given month, create expense transactions for every active subscription
    that has no transaction yet for that month.

    NOTE: unlike earlier versions of this function, we do NOT wait for billing_day
    to arrive before creating the current month's transaction. A subscription is a
    committed monthly cost — the user wants it counted as spent from day 1 of the
    month (so budget-remaining numbers are accurate all month, not just after the
    billing date happens to pass). The transaction's `date` field still uses the
    nominal billing_day (clamped to the month length) for record-keeping; it's
    just created immediately instead of waiting for that date to arrive.

    Safe to call multiple times — checks for existing transactions before inserting.
    Returns the number of transactions created.
    """
    import datetime
    first_day = datetime.date(year, month, 1)
    last_day_num = (datetime.date(year, month % 12 + 1, 1) - datetime.timedelta(days=1)).day \
                   if month < 12 else 31
    last_day = datetime.date(year, month, last_day_num)

    sb = _sb()

    # Active subscriptions that started before or during this month
    subs = (_by_household_owner(sb.table("subscriptions").select("*"))
              .eq("is_active", True)
              .lte("start_date", str(last_day))
              .execute().data)

    # Also include subscriptions cancelled DURING this month (they should still be billed)
    cancelled = (_by_household_owner(sb.table("subscriptions").select("*"))
                   .eq("is_active", False)
                   .lte("start_date", str(last_day))
                   .gte("end_date",   str(first_day))
                   .execute().data)

    created = 0
    for sub in subs + cancelled:
        billing_day = sub["billing_day"]

        # Clamp billing_day to the actual last day of the month
        actual_day = min(billing_day, last_day_num)
        txn_date = str(datetime.date(year, month, actual_day))

        # Skip if a transaction for this subscription already exists this month
        existing = (sb.table("transactions")
                      .select("id")
                      .eq("subscription_id", sub["id"])
                      .gte("date", str(first_day))
                      .lte("date", str(last_day))
                      .execute().data)
        if existing:
            continue

        sb.table("transactions").insert({
            "user_id":         sub["user_id"],
            "date":            txn_date,
            "category_id":     sub["category_id"],
            "subcategory_id":  sub["subcategory_id"],
            "description":     sub["name"],
            "amount":          sub["amount"],
            "type":            "expense",
            "subscription_id": sub["id"],
            "notes":           "Pago automático de suscripción",
        }).execute()
        created += 1

    return created


# ══════════════════════════════════════════════════════════════════════════════
# RECURRING EXPENSES — "gastos fijos" paid every month but with no fixed date
# ══════════════════════════════════════════════════════════════════════════════
# Example: the monthly payment to the household employee. The user always pays
# it, but on whatever day they get around to it at the end of the month — unlike
# a subscription there's no billing_day to anchor a transaction date to.
#
# Design: each active template gets a PENDING transaction created on the 1st of
# the month (is_pending=True) as soon as the month starts. That transaction
# already counts toward "gastos del mes" everywhere (Dashboard, Budget, etc.) —
# matching the same "counted from day 1" rule as subscriptions/debts — while
# `is_pending` lets Transactions.jsx show it as "pendiente" with a quick action
# to mark it paid. Marking it paid just updates that same row's `date` to today
# and clears `is_pending`; nothing new is inserted.

def get_or_create_misc_category() -> str:
    """Returns the UUID of the group's 'Gastos varios' category, the fallback when a
    recurring expense template (or an imported statement row) has no category."""
    return _get_or_create_named_category(
        "Gastos varios", {"icon": "📦", "color": "#94a3b8", "type": "variable", "sort_order": 98},
    )


def get_recurring_expenses(user_id: Optional[str] = None, include_inactive: bool = False) -> list[dict]:
    q = (_by_household_owner(_sb().table("recurring_expenses")
         .select("*, users(id, name, color, avatar)"))
         .order("created_at"))
    if not include_inactive:
        q = q.eq("is_active", True)
    if user_id:
        q = q.eq("user_id", user_id)
    return q.execute().data


def create_recurring_expense(
    name: str, amount: int,
    category_id: Optional[str] = None,
    subcategory_id: Optional[str] = None,
    icon: str = "📌", color: str = "#f59e0b",
    user_id: Optional[str] = None,
    start_date: Optional[str] = None, notes: Optional[str] = None,
) -> dict:
    from datetime import date as _date
    _ensure_user(user_id, allow_shared=True)
    _ensure_category(category_id)
    _ensure_subcategory(subcategory_id)
    resolved_category_id = category_id or get_or_create_misc_category()
    res = _sb().table("recurring_expenses").insert({
        "household_id":   _hh(),
        "name":           name,
        "amount":         amount,
        "category_id":    resolved_category_id,
        "subcategory_id": subcategory_id,
        "user_id":        user_id,
        "icon":           icon,
        "color":          color,
        "start_date":     start_date or str(_date.today()),
        "notes":          notes,
    }).execute()
    return res.data[0]


def update_recurring_expense(recurring_expense_id: str, **fields) -> dict:
    _ensure("recurring_expenses", recurring_expense_id, _by_household_owner, "id")
    if "user_id" in fields:
        _ensure_user(fields["user_id"], allow_shared=True)
    _ensure_category(fields.get("category_id"))
    _ensure_subcategory(fields.get("subcategory_id"))
    res = _sb().table("recurring_expenses").update(fields).eq("id", recurring_expense_id).execute()
    return res.data[0]


def cancel_recurring_expense(recurring_expense_id: str) -> dict:
    """Soft delete: marks inactive and records end_date for historical accuracy."""
    from datetime import date as _date
    _ensure("recurring_expenses", recurring_expense_id, _by_household_owner, "id")
    res = _sb().table("recurring_expenses").update({
        "is_active": False,
        "end_date":  str(_date.today()),
    }).eq("id", recurring_expense_id).execute()
    return res.data[0]


def process_pending_recurring_expenses(year: int, month: int) -> int:
    """
    For the given month, create ONE pending expense transaction (is_pending=True,
    dated the 1st of the month) per active recurring-expense template that
    doesn't have a transaction for that month yet.

    Safe to call multiple times — checks for an existing transaction (by
    recurring_expense_id + month) before inserting. Returns the number created.
    """
    import datetime
    first_day = datetime.date(year, month, 1)
    last_day = (datetime.date(year, month % 12 + 1, 1) - datetime.timedelta(days=1)) \
               if month < 12 else datetime.date(year, 12, 31)

    sb = _sb()

    # Active templates that started before or during this month
    templates = (_by_household_owner(sb.table("recurring_expenses").select("*"))
                   .eq("is_active", True)
                   .lte("start_date", str(last_day))
                   .execute().data)

    # Also include templates cancelled DURING this month (still owed for it)
    cancelled = (_by_household_owner(sb.table("recurring_expenses").select("*"))
                   .eq("is_active", False)
                   .lte("start_date", str(last_day))
                   .gte("end_date",   str(first_day))
                   .execute().data)

    created = 0
    for tmpl in templates + cancelled:
        existing = (sb.table("transactions")
                      .select("id")
                      .eq("recurring_expense_id", tmpl["id"])
                      .gte("date", str(first_day))
                      .lte("date", str(last_day))
                      .execute().data)
        if existing:
            continue

        sb.table("transactions").insert({
            "user_id":              tmpl["user_id"],
            "date":                 str(first_day),   # placeholder — real date set on completion
            "category_id":          tmpl["category_id"],
            "subcategory_id":       tmpl["subcategory_id"],
            "description":          tmpl["name"],
            "amount":               tmpl["amount"],
            "type":                 "expense",
            "recurring_expense_id": tmpl["id"],
            "is_pending":           True,
            "notes":                "Gasto fijo mensual — pendiente de marcar como pagado",
        }).execute()
        created += 1

    return created


def delete_debt_payment(payment_id: str) -> None:
    sb = _sb()
    # Fetch both debt_id and transaction_id before deletion
    rows = sb.table("debt_payments").select("debt_id, transaction_id").eq("id", payment_id).execute().data
    if not rows:
        raise NotFoundInScope()
    payment = rows[0]
    _ensure("debts", payment["debt_id"], _by_household_owner, "id")
    if payment:
        sb.table("debt_payments").delete().eq("id", payment_id).execute()
        # Also delete the linked transaction so it disappears from the transactions list
        if payment.get("transaction_id"):
            sb.table("transactions").delete().eq("id", payment["transaction_id"]).execute()
        sb.table("debts").update({"status": "active"}).eq("id", payment["debt_id"]).execute()


# ══════════════════════════════════════════════════════════════════════════════
# INCOME
# ══════════════════════════════════════════════════════════════════════════════

def get_income(year: int, month: int, user_id: Optional[str] = None) -> list[dict]:
    """Return effective income for the given month using carry-forward semantics.

    Identical logic to get_budget: the most recent entry per user at or before
    the requested month is used (carry-forward). Falls back to the earliest future
    entry if no prior entry exists for that user.
    """
    from collections import defaultdict

    q = _by_owner(_sb().table("income").select(
        "*, users(id, name, color, avatar)"
    )).eq("year", year)
    if user_id:
        q = q.eq("user_id", user_id)
    all_rows = q.execute().data

    groups: dict[str, list] = defaultdict(list)
    for row in all_rows:
        groups[row["user_id"]].append(row)

    effective = []
    for rows in groups.values():
        prior = [r for r in rows if r["month"] <= month]
        if prior:
            effective.append(max(prior, key=lambda r: r["month"]))
        else:
            effective.append(min(rows, key=lambda r: r["month"]))

    return effective


def upsert_income(
    user_id: str, year: int, month: int, amount: int,
    notes: Optional[str] = None,
) -> dict:
    """Create or update an income entry. Always records the change in income_history."""
    _ensure_user(user_id)
    sb = _sb()

    existing = sb.table("income").select("*") \
        .eq("user_id", user_id).eq("year", year).eq("month", month) \
        .execute().data

    if existing:
        old_amount = existing[0]["amount"]
        income_id  = existing[0]["id"]
        res = sb.table("income").update({"amount": amount, "notes": notes}) \
            .eq("id", income_id).execute()
        entry = res.data[0]
    else:
        old_amount = None
        res = sb.table("income").insert({
            "user_id": user_id,
            "year":    year,
            "month":   month,
            "amount":  amount,
            "notes":   notes,
        }).execute()
        entry      = res.data[0]
        income_id  = entry["id"]

    sb.table("income_history").insert({
        "income_id": income_id,
        "user_id":   user_id,
        "year":      year,
        "month":     month,
        "old_amount": old_amount,
        "new_amount": amount,
        "notes":      notes,
    }).execute()

    # Auto-generate income transaction for the saved month (idempotent)
    generate_income_transactions(year, month)

    return entry


def get_income_history(user_id: str) -> list[dict]:
    """Full audit log for a user's income changes, most recent first."""
    _ensure_user(user_id)
    res = _sb().table("income_history").select("*") \
        .eq("user_id", user_id) \
        .order("changed_at", desc=True) \
        .execute()
    return res.data


# ══════════════════════════════════════════════════════════════════════════════
# INCOME TRANSACTIONS — auto-generate monthly income entries in transactions
# ══════════════════════════════════════════════════════════════════════════════

def _get_or_create_income_category() -> str:
    """Returns the UUID of the group's 'Ingresos' category, creating it if absent."""
    return _get_or_create_named_category(
        "Ingresos", {"icon": "💰", "color": "#22c55e", "type": "variable", "sort_order": 0},
    )


def generate_income_transactions(year: int, month: int) -> int:
    """
    For the given month, create one income transaction per user who has
    declared income, if no income transaction already exists for that user
    in that month.  Idempotent — safe to call on every app load.
    Returns the number of new transactions created.
    """
    sb          = _sb()
    income_rows = get_income(year, month)
    if not income_rows:
        return 0

    cat_id  = _get_or_create_income_category()
    lo      = f"{year}-{month:02d}-01"
    hi      = f"{year}-{month+1:02d}-01" if month < 12 else f"{year+1}-01-01"
    created = 0

    for row in income_rows:
        user_id = row["user_id"]
        amount  = row.get("amount", 0)
        if amount <= 0:
            continue

        # Skip only if an auto-generated income transaction (in the "Ingresos" category)
        # already exists for this user+month.  Manual income entries in other categories
        # must not block the auto-generation (that was the original bug for Belmont).
        existing = sb.table("transactions").select("id") \
            .eq("user_id", user_id).eq("type", "income") \
            .eq("category_id", cat_id) \
            .gte("date", lo).lt("date", hi) \
            .execute()
        if existing.data:
            continue

        user_name = (row.get("users") or {}).get("name", "")
        desc      = f"Ingreso mensual{' – ' + user_name if user_name else ''}"

        sb.table("transactions").insert({
            "user_id":     user_id,
            "date":        lo,           # 1st of the month
            "category_id": cat_id,
            "description": desc,
            "amount":      amount,
            "type":        "income",
        }).execute()
        created += 1

    return created


def seed_income_transactions_history() -> int:
    """
    Generate income transactions for every month that has any transaction
    data, up to and including the current month.  Uses carry-forward income.
    Safe to call multiple times (idempotent per user+month).
    """
    from datetime import date as _date

    sb    = _sb()
    today = _date.today()

    # Collect every distinct year/month from the transactions table
    txns   = _by_household_owner(sb.table("transactions").select("date")).execute().data
    months = set()
    for t in txns:
        d = _date.fromisoformat(t["date"])
        if d <= today:
            months.add((d.year, d.month))

    # Always include the current month even if no transactions yet
    months.add((today.year, today.month))

    total = 0
    for (y, m) in sorted(months):
        total += generate_income_transactions(y, m)
    return total


# ══════════════════════════════════════════════════════════════════════════════
# PRIMAS (year-end / mid-year bonuses — auto-generate income transactions)
# ══════════════════════════════════════════════════════════════════════════════

def get_primas(user_id: Optional[str] = None) -> list[dict]:
    """Return all active primas, optionally filtered by user."""
    q = _by_owner(_sb().table("primas").select("*, users(id, name, color, avatar)")) \
        .eq("is_active", True).order("month")
    if user_id:
        q = q.eq("user_id", user_id)
    return q.execute().data


def create_prima(user_id: str, month: int, amount: int,
                 description: str = "Prima",
                 salary_pct: Optional[int] = None,
                 payment_day: int = 15) -> dict:
    _ensure_user(user_id)
    data: dict = {
        "user_id":     user_id,
        "month":       month,
        "amount":      amount,
        "description": description,
        "payment_day": payment_day,
    }
    if salary_pct is not None:
        data["salary_pct"] = salary_pct
    res = _sb().table("primas").insert(data).execute()
    return res.data[0]


def update_prima(prima_id: str, **fields) -> dict:
    _ensure("primas", prima_id, _by_owner, "id")
    res = _sb().table("primas").update(fields).eq("id", prima_id).execute()
    return res.data[0]


def delete_prima(prima_id: str) -> None:
    """Soft delete — keeps historical transactions linked to this prima intact."""
    _ensure("primas", prima_id, _by_owner, "id")
    _sb().table("primas").update({"is_active": False}).eq("id", prima_id).execute()


def process_pending_primas(year: int, month: int) -> int:
    """
    Idempotent: for each active prima configured for the given month, create
    an income transaction in that year/month if one does not already exist.
    Uses prima_id on the transactions table for idempotency.
    Returns the number of new transactions created.
    """
    from datetime import date as _date

    today = _date.today()
    if _date(year, month, 1) > _date(today.year, today.month, 1):
        return 0  # never process future months

    sb      = _sb()
    primas  = _by_owner(sb.table("primas").select("*")).eq("is_active", True).eq("month", month).execute().data
    if not primas:
        return 0

    import calendar as _cal

    cat_id  = _get_or_create_income_category()
    lo      = f"{year}-{month:02d}-01"
    hi      = f"{year}-{month+1:02d}-01" if month < 12 else f"{year+1}-01-01"
    last_day_of_month = _cal.monthrange(year, month)[1]
    created = 0

    for prima in primas:
        # Idempotency: one income transaction per prima per year
        existing = sb.table("transactions").select("id") \
            .eq("prima_id", prima["id"]) \
            .gte("date", lo).lt("date", hi).execute()
        if existing.data:
            continue

        # If salary_pct is set, compute the amount from the user's effective income
        if prima.get("salary_pct"):
            income_rows = get_income(year, month, prima["user_id"])
            base_income  = income_rows[0]["amount"] if income_rows else 0
            amount       = round(base_income * prima["salary_pct"] / 100)
        else:
            amount = prima["amount"]

        if amount <= 0:
            continue

        # Clamp payment_day to the actual last day of the month (e.g. Feb 30 → Feb 28)
        raw_day  = prima.get("payment_day") or 15
        pay_day  = min(raw_day, last_day_of_month)
        txn_date = f"{year}-{month:02d}-{pay_day:02d}"

        sb.table("transactions").insert({
            "user_id":     prima["user_id"],
            "date":        txn_date,
            "category_id": cat_id,
            "description": prima["description"],
            "amount":      amount,
            "type":        "income",
            "prima_id":    prima["id"],
        }).execute()
        created += 1

    return created


# ══════════════════════════════════════════════════════════════════════════════
# STATEMENT IMPORTS — bank statements turned into transactions
# ══════════════════════════════════════════════════════════════════════════════
# Orchestration (parsing, AI, duplicate detection) lives in
# data/statements/importer.py — these functions only read/write rows.

# Columns the importer needs to compare statement rows with existing transactions
_IMPORT_COMPARE_FIELDS = (
    "id, date, amount, description, type, category_id, subcategory_id, "
    "subscription_id, recurring_expense_id, debt_id, import_id, external_ref"
)


def get_transactions_between(user_id: str, date_from: str, date_to: str) -> list[dict]:
    """All of a user's transactions in [date_from, date_to], lightweight columns only."""
    _ensure_user(user_id)
    return (_by_household_owner(_sb().table("transactions").select(_IMPORT_COMPARE_FIELDS))
              .eq("user_id", user_id)
              .gte("date", date_from)
              .lte("date", date_to)
              .execute().data)


def insert_transactions(rows: list[dict]) -> list[dict]:
    """Bulk insert in a single request (much faster than one call per row)."""
    if not rows:
        return []
    for user_id in {r.get("user_id") for r in rows}:
        _ensure_user(user_id)
    for category_id in {r.get("category_id") for r in rows}:
        _ensure_category(category_id)
    return _sb().table("transactions").insert(rows).execute().data


def mark_transactions_reviewed(transaction_ids: list[str]) -> list[dict]:
    """Clear `needs_review` for many transactions at once (bulk "confirmar")."""
    if not transaction_ids:
        return []
    return (_by_household_owner(_sb().table("transactions")
              .update({"needs_review": False})
              .in_("id", transaction_ids))
              .execute().data)


def create_statement_import(fields: dict) -> dict:
    _ensure_user(fields.get("user_id"))
    return _sb().table("statement_imports").insert(fields).execute().data[0]


def update_statement_import(import_id: str, **fields) -> dict:
    _ensure("statement_imports", import_id, _by_owner, "id")
    return _sb().table("statement_imports").update(fields).eq("id", import_id).execute().data[0]


def get_statement_imports(user_id: Optional[str] = None) -> list[dict]:
    """Imports newest first, each with computed stats: txn_count, pending_count, total_amount."""
    sb = _sb()
    q = (_by_owner(sb.table("statement_imports").select("*, users(id, name, color, avatar)"))
           .order("created_at", desc=True))
    if user_id:
        q = q.eq("user_id", user_id)
    imports = q.execute().data
    if not imports:
        return []

    txns = (sb.table("transactions")
              .select("import_id, amount, type, needs_review")
              .in_("import_id", [i["id"] for i in imports])
              .execute().data)
    for imp in imports:
        own = [t for t in txns if t["import_id"] == imp["id"]]
        imp["txn_count"]     = len(own)
        imp["pending_count"] = sum(1 for t in own if t["needs_review"])
        imp["total_amount"]  = sum(t["amount"] for t in own if t["type"] == "expense")
    return imports


def get_statement_import(import_id: str) -> dict | None:
    """One import with its transactions (category/subcategory joined for display)."""
    sb = _sb()
    rows = (_by_owner(sb.table("statement_imports").select("*, users(id, name, color, avatar)"))
              .eq("id", import_id).limit(1).execute().data)
    if not rows:
        return None
    imp = rows[0]
    imp["transactions"] = (sb.table("transactions")
                             .select("*, categories(id, name, icon, color), subcategories(id, name)")
                             .eq("import_id", import_id)
                             .order("date", desc=True)
                             .execute().data)
    return imp


def delete_statement_import(import_id: str) -> None:
    # transactions.import_id has ON DELETE CASCADE → its transactions go too
    _ensure("statement_imports", import_id, _by_owner, "id")
    _sb().table("statement_imports").delete().eq("id", import_id).execute()


# ── Merchant rules (learned "comercio → nombre + categoría") ──────────────────

def get_merchant_rules() -> list[dict]:
    return _by_household(_sb().table("merchant_rules").select("*")).execute().data


def save_user_rules(rules: list[dict]) -> None:
    """Upsert the user's decisions. A user rule always replaces an AI rule for the same pattern.

    rules: [{pattern, display_name, category_id, subcategory_id}]
    """
    if not rules:
        return
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    # One row per pattern: if the same merchant was reviewed twice, the last decision wins
    unique = {r["pattern"]: {**r, "household_id": _hh(), "source": "user", "updated_at": now} for r in rules}
    _sb().table("merchant_rules").upsert(list(unique.values()), on_conflict="household_id,pattern").execute()


def save_ai_rules(rules: list[dict]) -> None:
    """Store AI suggestions for next time, but NEVER overwrite an existing rule
    (it may be the user's own decision) — hence ignore_duplicates."""
    if not rules:
        return
    unique = {r["pattern"]: {**r, "household_id": _hh(), "source": "ai"} for r in rules}
    _sb().table("merchant_rules").upsert(
        list(unique.values()), on_conflict="household_id,pattern", ignore_duplicates=True
    ).execute()


# ══════════════════════════════════════════════════════════════════════════════
# SAVINGS PRODUCTS — CDT, fondos y bolsillos
# ══════════════════════════════════════════════════════════════════════════════
# The current balance is never stored: it's computed from the opening balance
# plus every movement, the same way debts compute their pending amount. That
# keeps a full history and makes deleting a wrong movement fix the balance.
#
# Deposits/withdrawals can also create a transaction so the month's cash flow
# adds up: money moved INTO savings left your account (expense in "Ahorro e
# inversión", which the Dashboard counts as saved, not spent); money taken OUT
# came back (income in "Retiros de ahorro", which projections don't treat as
# recurring income). Adjustments never create transactions: they're the bank
# reporting a new value (yield or loss), not money you moved.

SAVINGS_TYPES = {"cdt": "CDT", "fund": "Fondo", "pocket": "Bolsillo"}


def _compute_savings_stats(product: dict) -> dict:
    """balance, total_deposited, total_withdrawn, total_yield, monthly_yield, value_in_12m,
    value_at_maturity (CDT). Rates are effective annual (EA)."""
    moves = product.get("savings_movements") or []
    deposited = sum(m["amount"] for m in moves if m["type"] == "deposit")
    withdrawn = sum(m["amount"] for m in moves if m["type"] == "withdrawal")
    adjusted  = sum(m["amount"] for m in moves if m["type"] == "adjustment")
    balance = product.get("opening_balance", 0) + deposited - withdrawn + adjusted

    rate = float(product.get("annual_rate") or 0) / 100
    monthly_rate = (1 + rate) ** (1 / 12) - 1 if rate > 0 else 0.0

    value_at_maturity = None
    if product.get("type") == "cdt" and product.get("maturity_date"):
        days_left = max((_date_cls.fromisoformat(product["maturity_date"][:10]) - _date_cls.today()).days, 0)
        value_at_maturity = round(balance * (1 + rate) ** (days_left / 365))

    product["savings_movements"] = sorted(moves, key=lambda m: (m["date"], m.get("created_at") or ""), reverse=True)
    product.update(
        balance=balance,
        total_deposited=deposited,
        total_withdrawn=withdrawn,
        total_yield=adjusted,
        monthly_yield=round(max(balance, 0) * monthly_rate),
        value_in_12m=round(max(balance, 0) * (1 + rate)),
        value_at_maturity=value_at_maturity,
    )
    return product


def _attach_savings_movements(products: list[dict]) -> list[dict]:
    for p in products:
        p["savings_movements"] = []
    if products:
        rows = _sb().table("savings_movements").select("*") \
            .in_("product_id", [p["id"] for p in products]).execute().data
        for row in rows:
            next(p for p in products if p["id"] == row["product_id"])["savings_movements"].append(row)
    return [_compute_savings_stats(p) for p in products]


def get_savings_products(include_closed: bool = False) -> list[dict]:
    q = _by_household_owner(_sb().table("savings_products").select("*, users(id, name, color, avatar)"))
    if not include_closed:
        q = q.eq("status", "active")
    return _attach_savings_movements(q.order("created_at").execute().data)


def get_savings_product(product_id: str) -> dict:
    row = _ensure("savings_products", product_id, _by_household_owner, "*, users(id, name, color, avatar)")
    return _attach_savings_movements([row])[0]


def create_savings_product(
    type_: str, name: str, opening_balance: int,
    user_id: Optional[str] = None, institution: Optional[str] = None,
    annual_rate: Optional[float] = None, start_date: Optional[str] = None,
    maturity_date: Optional[str] = None, color: str = "#10b981", notes: Optional[str] = None,
) -> dict:
    _ensure_user(user_id, allow_shared=True)
    row = _sb().table("savings_products").insert({
        "household_id":    _hh(),
        "user_id":         user_id,
        "type":            type_,
        "name":            name,
        "institution":     institution,
        "opening_balance": opening_balance,
        "annual_rate":     annual_rate,
        "start_date":      start_date or str(_date_cls.today()),
        "maturity_date":   maturity_date if type_ == "cdt" else None,
        "color":           color,
        "status":          "active",
        "notes":           notes,
    }).execute().data[0]
    return get_savings_product(row["id"])


def update_savings_product(product_id: str, **fields) -> dict:
    _ensure("savings_products", product_id, _by_household_owner, "id")
    if "user_id" in fields:
        _ensure_user(fields["user_id"], allow_shared=True)
    _sb().table("savings_products").update(fields).eq("id", product_id).execute()
    return get_savings_product(product_id)


def delete_savings_product(product_id: str) -> None:
    """Deletes the product and its movement history. Transactions it created stay:
    they're part of what really happened in each month's cash flow."""
    _ensure("savings_products", product_id, _by_household_owner, "id")
    _sb().table("savings_products").delete().eq("id", product_id).execute()


def create_savings_movement(
    product_id: str, type_: str, amount: int, date: str,
    user_id: Optional[str] = None, notes: Optional[str] = None,
    record_transaction: bool = True,
) -> dict:
    product = get_savings_product(product_id)
    actor = user_id or product.get("user_id") or current_scope().user_id
    _ensure_user(actor)

    if type_ == "withdrawal" and amount > product["balance"]:
        raise NotAllowed(f"No puedes retirar más de lo que hay en {product['name']} "
                         f"(${product['balance']:,}).".replace(",", "."))

    tx_id = None
    if record_transaction and type_ in ("deposit", "withdrawal"):
        label = SAVINGS_TYPES.get(product["type"], "Ahorro")
        if type_ == "deposit":
            cat_id = _get_or_create_named_category(
                "Ahorro e inversión", {"icon": "🐷", "color": "#10b981", "type": "fixed", "sort_order": 13},
            )
            description, tx_type = f"Ahorro · {product['name']}", "expense"
        else:
            cat_id = _get_or_create_named_category(
                "Retiros de ahorro", {"icon": "🏧", "color": "#0ea5e9", "type": "variable", "sort_order": 2},
            )
            description, tx_type = f"Retiro · {product['name']}", "income"
        tx_id = _sb().table("transactions").insert({
            "user_id": actor, "date": date, "category_id": cat_id, "description": description,
            "amount": amount, "type": tx_type, "notes": notes or f"{label}: {product['name']}",
        }).execute().data[0]["id"]

    return _sb().table("savings_movements").insert({
        "product_id": product_id, "type": type_, "amount": amount, "date": date,
        "user_id": actor, "transaction_id": tx_id, "notes": notes,
    }).execute().data[0]


def update_savings_balance(product_id: str, real_balance: int, date: str, notes: Optional[str] = None) -> dict:
    """'Actualizar saldo': record the difference to the bank's value as an adjustment (yield)."""
    product = get_savings_product(product_id)
    diff = real_balance - product["balance"]
    if diff != 0:
        _sb().table("savings_movements").insert({
            "product_id": product_id, "type": "adjustment", "amount": diff, "date": date,
            "user_id": current_scope().user_id, "notes": notes or "Actualización del saldo",
        }).execute()
    return get_savings_product(product_id)


def delete_savings_movement(movement_id: str) -> None:
    """Removes the movement and the transaction it created (if any)."""
    rows = _sb().table("savings_movements").select("*").eq("id", movement_id).execute().data
    if not rows:
        raise NotFoundInScope()
    _ensure("savings_products", rows[0]["product_id"], _by_household_owner, "id")
    _sb().table("savings_movements").delete().eq("id", movement_id).execute()
    if rows[0].get("transaction_id"):
        _sb().table("transactions").delete().eq("id", rows[0]["transaction_id"]).execute()


# ══════════════════════════════════════════════════════════════════════════════
# AUTH + HOUSEHOLDS — runs WITHOUT a scope (login / registration happen before it)
# ══════════════════════════════════════════════════════════════════════════════
# These functions take explicit ids instead of reading current_scope(). The API
# layer (api/routes/auth.py, api/routes/household.py) is responsible for checking
# who may call them (e.g. only admins manage members).

def auth_find_user_by_username(username: str) -> dict | None:
    """Full user row INCLUDING password_hash — only for verifying a login."""
    rows = _sb().table("users").select("*").ilike("username", username.strip()).execute().data
    # ilike = case-insensitive match, but "_" is a wildcard there → keep only the exact one
    return next((r for r in rows if (r.get("username") or "").lower() == username.strip().lower()), None)


def auth_get_user(user_id: str) -> dict | None:
    """Full user row INCLUDING password_hash — never return it to the browser."""
    rows = _sb().table("users").select("*").eq("id", user_id).limit(1).execute().data
    return rows[0] if rows else None


def auth_visible_user_ids(user_id: str, household_id: str) -> list[str]:
    """The user + every member of the same group who shares their data with them."""
    sb = _sb()
    owners = [r["owner_id"] for r in
              sb.table("data_shares").select("owner_id").eq("viewer_id", user_id).execute().data]
    if owners:
        same_group = sb.table("users").select("id").eq("household_id", household_id) \
            .in_("id", owners).execute().data
        owners = [r["id"] for r in same_group]
    return [user_id, *owners]


def username_taken(username: str) -> bool:
    return auth_find_user_by_username(username) is not None


def create_household(name: str, invite_code: str) -> dict:
    return _sb().table("households").insert({"name": name, "invite_code": invite_code}).execute().data[0]


def get_household_by_invite(invite_code: str) -> dict | None:
    rows = _sb().table("households").select("*").eq("invite_code", invite_code.strip().upper()) \
        .limit(1).execute().data
    return rows[0] if rows else None


def get_household(household_id: str) -> dict | None:
    rows = _sb().table("households").select("*").eq("id", household_id).limit(1).execute().data
    return rows[0] if rows else None


def update_household(household_id: str, **fields) -> dict:
    return _sb().table("households").update(fields).eq("id", household_id).execute().data[0]


def seed_household_categories(household_id: str) -> None:
    """Give a brand-new group the starter categories (db/default_categories.py)."""
    from db.default_categories import DEFAULT_CATEGORIES

    sb = _sb()
    cats = sb.table("categories").insert([
        {"household_id": household_id, "name": name, "icon": icon, "color": color,
         "type": type_, "sort_order": i, "is_active": True}
        for i, (name, icon, color, type_, _subs) in enumerate(DEFAULT_CATEGORIES)
    ]).execute().data
    ids = {c["name"]: c["id"] for c in cats}
    subs = [
        {"category_id": ids[name], "name": sub, "sort_order": j, "is_active": True}
        for name, _icon, _color, _type, sub_names in DEFAULT_CATEGORIES
        for j, sub in enumerate(sub_names)
    ]
    if subs:
        sb.table("subcategories").insert(subs).execute()


def create_user(name: str, username: str, password_hash: Optional[str],
                household_id: str, role: str, color: str) -> dict:
    row = _sb().table("users").insert({
        "name":          name,
        "username":      username,
        "password_hash": password_hash,
        "household_id":  household_id,
        "role":          role,
        "color":         color,
        "avatar":        (name.strip()[:1] or "?").upper(),
    }).execute().data[0]
    return {k: v for k, v in row.items() if k != "password_hash"}


def update_user(user_id: str, **fields) -> dict:
    row = _sb().table("users").update(fields).eq("id", user_id).execute().data[0]
    return {k: v for k, v in row.items() if k != "password_hash"}


def get_household_members(household_id: str) -> list[dict]:
    """Members with a has_password flag (the hash itself never leaves this module)."""
    rows = _sb().table("users").select("*").eq("household_id", household_id).order("created_at").execute().data
    return [
        {**{k: v for k, v in r.items() if k != "password_hash"}, "has_password": bool(r.get("password_hash"))}
        for r in rows
    ]


def get_household_shares(household_id: str) -> list[dict]:
    """All "viewer can see owner" pairs inside the group."""
    member_ids = [m["id"] for m in _sb().table("users").select("id").eq("household_id", household_id).execute().data]
    if not member_ids:
        return []
    return _sb().table("data_shares").select("owner_id, viewer_id").in_("owner_id", member_ids).execute().data


def set_share(owner_id: str, viewer_id: str, allowed: bool) -> None:
    sb = _sb()
    if allowed:
        sb.table("data_shares").upsert({"owner_id": owner_id, "viewer_id": viewer_id},
                                       on_conflict="owner_id,viewer_id").execute()
    else:
        sb.table("data_shares").delete().eq("owner_id", owner_id).eq("viewer_id", viewer_id).execute()


def delete_member(user_id: str) -> None:
    """Remove a member and ALL their personal data. Group-shared items stay.

    Order matters because of foreign keys: first the rows that point to the
    member, then the member. References they left on shared items (who paid an
    installment, who received a retanqueo...) are cleared instead of deleted.
    """
    sb = _sb()
    sb.table("debt_payments").update({"paid_by": None}).eq("paid_by", user_id).execute()
    sb.table("debt_disbursements").update({"received_by": None}).eq("received_by", user_id).execute()
    sb.table("budget_history").update({"changed_by": None}).eq("changed_by", user_id).execute()
    sb.table("savings_movements").update({"user_id": None}).eq("user_id", user_id).execute()
    # statement_imports → cascades to the transactions they created
    for table in ("statement_imports", "transactions", "budget_history", "budget",
                  "income_history", "income", "primas"):
        sb.table(table).delete().eq("user_id", user_id).execute()
    for table in ("subscriptions", "recurring_expenses", "debts", "savings_products"):
        sb.table(table).delete().eq("user_id", user_id).execute()
    sb.table("users").delete().eq("id", user_id).execute()
