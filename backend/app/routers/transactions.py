from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, Supplier, Transaction
from ..schemas import ConfirmRequest, PreviewRequest, ReversalRequest
from ..services.common import get_shop, transaction_dict
from ..services.transaction_engine import (
    confirm_draft,
    create_draft,
    reversal_preview,
    reverse_transaction,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/preview")
def preview(payload: PreviewRequest, db: Session = Depends(get_db)):
    shop = get_shop(db)
    return create_draft(db, shop, payload)


@router.post("/confirm")
def confirm(payload: ConfirmRequest, db: Session = Depends(get_db)):
    if not payload.confirmed:
        raise HTTPException(
            status_code=422,
            detail={"code": "CONFIRMATION_REQUIRED", "message": "Review the preview and confirm explicitly before saving."},
        )
    shop = get_shop(db)
    txn, replayed = confirm_draft(
        db,
        shop,
        payload.draft_id,
        payload.idempotency_key,
        payload.expected_preview_hash,
    )
    return {"transaction": txn, "replayed": replayed, "saved": True}


@router.get("")
def list_transactions(
    transaction_type: str | None = None,
    status: str | None = None,
    search: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    min_amount_paise: int | None = Query(default=None, ge=0),
    max_amount_paise: int | None = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    query = select(Transaction).where(Transaction.shop_id == shop.id)
    if transaction_type:
        query = query.where(Transaction.transaction_type == transaction_type.upper())
    if status:
        query = query.where(Transaction.status == status.upper())
    if start:
        query = query.where(Transaction.created_at >= start)
    if end:
        query = query.where(Transaction.created_at <= end)
    if min_amount_paise is not None:
        query = query.where(Transaction.total_paise >= min_amount_paise)
    if max_amount_paise is not None:
        query = query.where(Transaction.total_paise <= max_amount_paise)
    if search:
        term = f"%{search.strip()}%"
        customer_ids = select(Customer.id).where(Customer.name.ilike(term))
        supplier_ids = select(Supplier.id).where(Supplier.name.ilike(term))
        query = query.where(
            or_(
                Transaction.public_id.ilike(term),
                Transaction.customer_id.in_(customer_ids),
                Transaction.supplier_id.in_(supplier_ids),
                Transaction.notes.ilike(term),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(db.scalars(query.order_by(Transaction.created_at.desc(), Transaction.id.desc()).limit(limit).offset(offset)))
    return {
        "items": [transaction_dict(db, txn, detailed=False) for txn in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{transaction_id}")
def transaction_detail(transaction_id: int, db: Session = Depends(get_db)):
    shop = get_shop(db)
    txn = db.get(Transaction, transaction_id)
    if txn is None or txn.shop_id != shop.id:
        raise HTTPException(
            status_code=404,
            detail={"code": "TRANSACTION_NOT_FOUND", "message": "Transaction was not found."},
        )
    data = transaction_dict(db, txn)
    if txn.reversal_of_id:
        original = db.get(Transaction, txn.reversal_of_id)
        data["original_transaction"] = transaction_dict(db, original, detailed=False) if original else None
    reversal = db.scalar(select(Transaction).where(Transaction.reversal_of_id == txn.id))
    data["reversal_transaction"] = transaction_dict(db, reversal, detailed=False) if reversal else None
    data["can_reverse"] = txn.status == "COMPLETED" and txn.transaction_type not in ("REVERSAL", "STOCK_ADJUSTMENT") and reversal is None
    return data


@router.post("/{transaction_id}/reversal-preview")
def preview_reversal(transaction_id: int, db: Session = Depends(get_db)):
    shop = get_shop(db)
    return reversal_preview(db, shop, transaction_id)


@router.post("/{transaction_id}/reverse")
def reverse(transaction_id: int, payload: ReversalRequest, db: Session = Depends(get_db)):
    if not payload.confirmed or not payload.expected_preview_hash:
        raise HTTPException(status_code=422, detail={"code": "CONFIRMATION_REQUIRED", "message": "Review and explicitly confirm the reversal preview."})
    shop = get_shop(db)
    txn, replayed = reverse_transaction(db, shop, transaction_id, payload.idempotency_key, payload.reason, payload.expected_preview_hash)
    return {"transaction": txn, "replayed": replayed, "saved": True}
