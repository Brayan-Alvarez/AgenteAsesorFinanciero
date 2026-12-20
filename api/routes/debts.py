"""
debts.py — CRUD endpoints for debts and debt payments.

GET    /api/debts?user_id=
POST   /api/debts
PUT    /api/debts/{id}
DELETE /api/debts/{id}
POST   /api/debts/process?year=&month=   → idempotent auto-installment generator
POST   /api/debts/{id}/payments
DELETE /api/debt-payments/{id}
POST   /api/debts/{id}/disbursements      → "retanqueo": borrow more on an existing debt
DELETE /api/debt-disbursements/{id}
"""

import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from postgrest.exceptions import APIError
from api.models import (
    DebtCreate, DebtDisbursementCreate, DebtOut, DebtPaymentCreate, DebtUpdate,
)
import db.queries as q

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/debts", response_model=list[DebtOut])
async def list_debts(user_id: Optional[str] = Query(None)):
    try:
        return q.get_debts(user_id)
    except Exception as exc:
        logger.exception("GET /api/debts failed.")
        raise HTTPException(500, "Could not load debts.") from exc


@router.post("/debts", response_model=DebtOut, status_code=201)
async def create_debt(body: DebtCreate):
    try:
        debt = q.create_debt(
            name                     = body.name,
            total_amount             = body.total_amount,
            user_id                  = body.user_id,
            description              = body.description,
            color                    = body.color,
            due_date                 = body.due_date,
            installment_amount       = body.installment_amount,
            installment_amount_2     = body.installment_amount_2,
            annual_rate              = body.annual_rate,
            payment_day              = body.payment_day,
            payment_day_2            = body.payment_day_2,
            auto_pay                 = body.auto_pay,
            historical_capital_paid  = body.historical_capital_paid,
            historical_interest_paid = body.historical_interest_paid,
        )
        return q.get_debt(debt["id"])
    except Exception as exc:
        logger.exception("POST /api/debts failed.")
        raise HTTPException(500, "Could not create debt.") from exc


# NOTE: /debts/process must be registered before /debts/{debt_id} to avoid
# FastAPI treating "process" as a path parameter.
@router.post("/debts/process")
async def process_debt_installments(
    year:  int = Query(...),
    month: int = Query(..., ge=1, le=12),
) -> dict:
    """Idempotent: creates auto-pay installment transactions for all eligible debts,
    plus the income transaction of any retanqueo that doesn't have one yet."""
    try:
        created = q.process_pending_debt_installments(year, month)
    except Exception as exc:
        logger.exception("POST /api/debts/process failed.")
        raise HTTPException(500, "Could not process debt installments.") from exc

    # Separate try: a missing 014 migration must not break installment processing
    try:
        created += q.record_missing_disbursement_income()
    except APIError as exc:
        logger.warning("Retanqueo income backfill skipped (run migration 014?): %s", exc.message)
    return {"created": created}


@router.put("/debts/{debt_id}", response_model=DebtOut)
async def update_debt(debt_id: str, body: DebtUpdate):
    try:
        fields = body.model_dump(exclude_none=True)
        if not fields:
            raise HTTPException(400, "No fields to update.")
        return q.update_debt(debt_id, **fields)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("PUT /api/debts/%s failed.", debt_id)
        raise HTTPException(500, "Could not update debt.") from exc


@router.delete("/debts/{debt_id}", status_code=204)
async def delete_debt(debt_id: str):
    try:
        q.delete_debt(debt_id)
    except Exception as exc:
        logger.exception("DELETE /api/debts/%s failed.", debt_id)
        raise HTTPException(500, "Could not delete debt.") from exc


@router.post("/debts/{debt_id}/payments", status_code=201)
async def add_payment(debt_id: str, body: DebtPaymentCreate):
    try:
        return q.create_debt_payment(
            debt_id         = debt_id,
            amount          = body.amount,
            date            = body.date,
            paid_by         = body.paid_by,
            description     = body.description,
            notes           = body.notes,
            capital_amount  = body.capital_amount,
            interest_amount = body.interest_amount,
        )
    except Exception as exc:
        logger.exception("POST /api/debts/%s/payments failed.", debt_id)
        raise HTTPException(500, "Could not add payment.") from exc


@router.delete("/debt-payments/{payment_id}", status_code=204)
async def delete_payment(payment_id: str):
    try:
        q.delete_debt_payment(payment_id)
    except Exception as exc:
        logger.exception("DELETE /api/debt-payments/%s failed.", payment_id)
        raise HTTPException(500, "Could not delete payment.") from exc


# Postgres / PostgREST error codes → user-facing explanation. These describe
# configuration problems (not data), so they're safe to return to the client and
# save a trip to the Railway logs when a retanqueo can't be saved.
_DISBURSEMENT_ERRORS = {
    "42501":    "Supabase rechazó el retanqueo por permisos (RLS o GRANT en debt_disbursements).",
    "42P01":    "La tabla debt_disbursements no existe en Supabase.",
    "PGRST205": "Supabase no encuentra la tabla debt_disbursements (recarga el schema cache).",
    "PGRST204": "A la tabla debt_disbursements le falta una columna (revisa la migración).",
    "23503":    "La deuda o el usuario indicado no existe.",
}


@router.post("/debts/{debt_id}/disbursements", status_code=201)
async def add_disbursement(debt_id: str, body: DebtDisbursementCreate):
    try:
        return q.create_debt_disbursement(
            debt_id     = debt_id,
            amount      = body.amount,
            date        = body.date,
            received_by = body.received_by,
            description = body.description,
            notes       = body.notes,
        )
    except APIError as exc:
        logger.exception("POST /api/debts/%s/disbursements failed: %s", debt_id, exc.message)
        detail = _DISBURSEMENT_ERRORS.get(exc.code or "", f"Supabase error {exc.code}.")
        raise HTTPException(500, detail) from exc
    except Exception as exc:
        logger.exception("POST /api/debts/%s/disbursements failed.", debt_id)
        raise HTTPException(500, "Could not add disbursement.") from exc


@router.delete("/debt-disbursements/{disbursement_id}", status_code=204)
async def delete_disbursement(disbursement_id: str):
    try:
        q.delete_debt_disbursement(disbursement_id)
    except Exception as exc:
        logger.exception("DELETE /api/debt-disbursements/%s failed.", disbursement_id)
        raise HTTPException(500, "Could not delete disbursement.") from exc
