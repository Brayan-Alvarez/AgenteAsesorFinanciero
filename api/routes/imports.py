"""
imports.py — Bank statement imports ("Extractos").

POST   /api/imports/parse     multipart: file, user_id, password? → preview (saves nothing)
POST   /api/imports           commit the reviewed preview → creates import + transactions
GET    /api/imports?user_id=  list imports with stats (txn_count, pending_count, total_amount)
GET    /api/imports/{id}      one import with its transactions
DELETE /api/imports/{id}      delete an import AND the transactions it created
POST   /api/imports/review    confirm name/category of imported transactions (learns rules)

The uploaded PDF is processed in memory and never stored.
"""

import logging
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

import db.queries as q
from api.models import ImportCommit, ReviewRequest
from data.statements import StatementError
from data.statements import importer

logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_PDF_BYTES = 10 * 1024 * 1024   # bank statements are a few hundred KB


@router.post("/imports/parse")
async def parse_statement_route(
    file:     UploadFile = File(...),
    user_id:  str = Form(...),
    password: Optional[str] = Form(None),
) -> dict:
    content = await file.read()
    if not content:
        raise HTTPException(422, {"code": "invalid_pdf", "message": "El archivo está vacío."})
    if len(content) > _MAX_PDF_BYTES:
        raise HTTPException(422, {"code": "invalid_pdf", "message": "El archivo supera 10 MB."})
    try:
        return importer.build_preview(content, file.filename, user_id, password)
    except StatementError as exc:
        # Expected, user-facing problems (password, unknown bank...) → 422 with a code
        raise HTTPException(422, {"code": exc.code, "message": str(exc)}) from exc
    except Exception as exc:
        logger.exception("POST /api/imports/parse failed.")
        raise HTTPException(500, {"code": "server_error", "message": "No pudimos procesar el extracto."}) from exc


@router.post("/imports", status_code=201)
async def commit_import_route(body: ImportCommit) -> dict:
    try:
        return importer.commit_import(body.model_dump())
    except Exception as exc:
        logger.exception("POST /api/imports failed.")
        raise HTTPException(500, "Could not save the import.") from exc


@router.get("/imports")
async def list_imports(user_id: Optional[str] = Query(None)) -> list:
    try:
        return q.get_statement_imports(user_id)
    except Exception as exc:
        logger.exception("GET /api/imports failed.")
        raise HTTPException(500, "Could not load imports.") from exc


# NOTE: /imports/review is a POST, so it can't collide with GET /imports/{id}.
@router.post("/imports/review")
async def review_route(body: ReviewRequest) -> list:
    try:
        # exclude_unset keeps an explicit `subcategory_id: null` (= clear it)
        return importer.review_transactions([i.model_dump(exclude_unset=True) for i in body.items])
    except Exception as exc:
        logger.exception("POST /api/imports/review failed.")
        raise HTTPException(500, "Could not save the review.") from exc


@router.get("/imports/{import_id}")
async def get_import(import_id: str) -> dict:
    try:
        imp = q.get_statement_import(import_id)
    except Exception as exc:
        logger.exception("GET /api/imports/%s failed.", import_id)
        raise HTTPException(500, "Could not load the import.") from exc
    if imp is None:
        raise HTTPException(404, "No encontramos ese extracto. Es posible que se haya eliminado.")
    return imp


@router.delete("/imports/{import_id}", status_code=204)
async def delete_import(import_id: str) -> None:
    try:
        q.delete_statement_import(import_id)
    except Exception as exc:
        logger.exception("DELETE /api/imports/%s failed.", import_id)
        raise HTTPException(500, "Could not delete the import.") from exc
