"""
savings.py — Savings products: CDT, fondos y bolsillos.

GET    /api/savings?include_closed=        products with computed balance and projections
POST   /api/savings                        create (with its current balance)
PUT    /api/savings/{id}                   edit (name, rate, maturity, close it...)
DELETE /api/savings/{id}                   delete product + its history
POST   /api/savings/{id}/movements         deposit / withdrawal
POST   /api/savings/{id}/balance           "actualizar saldo" to the bank's real value
DELETE /api/savings-movements/{id}         remove a movement (and its transaction)

Every query is limited to the caller's group / visible people by db/queries.py.
"""

from fastapi import APIRouter, HTTPException, Query

import db.queries as q
from api.models import SavingsBalanceUpdate, SavingsMovementCreate, SavingsProductCreate, SavingsProductUpdate

router = APIRouter()


@router.get("/savings")
async def list_savings(include_closed: bool = Query(False)) -> list:
    return q.get_savings_products(include_closed=include_closed)


@router.post("/savings", status_code=201)
async def create_savings(body: SavingsProductCreate) -> dict:
    if body.type == "cdt" and body.maturity_date and body.start_date and body.maturity_date <= body.start_date:
        raise HTTPException(422, "La fecha de vencimiento debe ser posterior a la de apertura.")
    return q.create_savings_product(
        type_=body.type, name=body.name.strip(), opening_balance=body.opening_balance,
        user_id=body.user_id, institution=(body.institution or "").strip() or None,
        annual_rate=body.annual_rate, start_date=body.start_date, maturity_date=body.maturity_date,
        color=body.color, notes=body.notes,
    )


@router.put("/savings/{product_id}")
async def update_savings(product_id: str, body: SavingsProductUpdate) -> dict:
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "No hay cambios para guardar.")
    return q.update_savings_product(product_id, **fields)


@router.delete("/savings/{product_id}", status_code=204)
async def delete_savings(product_id: str) -> None:
    q.delete_savings_product(product_id)


@router.post("/savings/{product_id}/movements", status_code=201)
async def add_movement(product_id: str, body: SavingsMovementCreate) -> dict:
    q.create_savings_movement(
        product_id, body.type, body.amount, body.date,
        user_id=body.user_id, notes=body.notes, record_transaction=body.record_transaction,
    )
    return q.get_savings_product(product_id)


@router.post("/savings/{product_id}/balance")
async def update_balance(product_id: str, body: SavingsBalanceUpdate) -> dict:
    return q.update_savings_balance(product_id, body.balance, body.date, body.notes)


@router.delete("/savings-movements/{movement_id}", status_code=204)
async def delete_movement(movement_id: str) -> None:
    q.delete_savings_movement(movement_id)
