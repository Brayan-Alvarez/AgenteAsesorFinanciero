"""
recurring_expenses.py — CRUD + auto-processing for "gastos fijos" that are
paid every month but have no fixed calendar date (unlike subscriptions, which
have a billing_day). Example: the monthly payment to the household employee.

GET    /api/recurring-expenses
POST   /api/recurring-expenses
POST   /api/recurring-expenses/process  → idempotent, creates pending transactions
PUT    /api/recurring-expenses/{id}
DELETE /api/recurring-expenses/{id}     → soft delete (end_date + is_active=False)

To mark a pending transaction as actually paid, use the regular transaction
endpoint: PUT /api/transactions/db/{id} with { "is_pending": false, "date": "<today>" }.
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from api.models import RecurringExpenseCreate, RecurringExpenseUpdate
from db import queries

router = APIRouter()


@router.get("/recurring-expenses")
async def list_recurring_expenses(
    user_id:          Optional[str] = Query(None),
    include_inactive: bool          = Query(False),
) -> list:
    return queries.get_recurring_expenses(user_id=user_id, include_inactive=include_inactive)


@router.post("/recurring-expenses", status_code=201)
async def create_recurring_expense_route(body: RecurringExpenseCreate) -> dict:
    return queries.create_recurring_expense(
        name           = body.name,
        amount         = body.amount,
        category_id    = body.category_id,    # None → backend auto-assigns "Gastos varios"
        subcategory_id = body.subcategory_id,
        icon           = body.icon,
        color          = body.color,
        user_id        = body.user_id,
        start_date     = body.start_date,
        notes          = body.notes,
    )


# NOTE: define /process before /{id} so FastAPI doesn't swallow it as a path param.
@router.post("/recurring-expenses/process")
async def process_recurring_expenses(
    year:  int = Query(..., description="Year to process (e.g. 2026)"),
    month: int = Query(..., ge=1, le=12, description="Month 1–12"),
) -> dict:
    """Idempotent endpoint that creates one PENDING expense transaction per
    active recurring-expense template that doesn't have one yet this month."""
    created = queries.process_pending_recurring_expenses(year, month)
    return {"created": created}


@router.put("/recurring-expenses/{recurring_expense_id}")
async def update_recurring_expense_route(recurring_expense_id: str, body: RecurringExpenseUpdate) -> dict:
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No hay cambios para guardar.")
    return queries.update_recurring_expense(recurring_expense_id, **fields)


@router.delete("/recurring-expenses/{recurring_expense_id}")
async def cancel_recurring_expense_route(recurring_expense_id: str) -> dict:
    """Soft-delete: sets is_active=False and end_date=today. The template stops
    generating new pending transactions from the following month onward."""
    return queries.cancel_recurring_expense(recurring_expense_id)
