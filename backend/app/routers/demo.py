"""Demo data reset.

Only available while `DEMO_MODE` is on. It returns the shop to the exact
opening state used by the acceptance scenario: opening stock, zero balances
and no transactions, so a demo or an automated run always starts from the same
numbers.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..models import (
    AuditLog,
    Customer,
    Expense,
    LedgerEntry,
    Payment,
    Product,
    ProductAlias,
    Shop,
    StockMovement,
    Supplier,
    SyncRecord,
    Transaction,
    TransactionDraft,
    TransactionItem,
)
from ..services.seed import seed_demo

router = APIRouter(prefix="/demo", tags=["demo"])


@router.post("/reset")
def reset_demo(db: Session = Depends(get_db)):
    if not config.demo_mode():
        raise HTTPException(
            status_code=403,
            detail={
                "code": "DEMO_MODE_OFF",
                "message": "Demo reset is only available while DEMO_MODE is enabled.",
            },
        )
    shop = db.scalar(select(Shop).order_by(Shop.id))
    if shop is None:
        shop = seed_demo(db)
        return {"reset": True, "shop_id": shop.id, "transactions": 0}

    transaction_ids = select(Transaction.id).where(Transaction.shop_id == shop.id)
    product_ids = select(Product.id).where(Product.shop_id == shop.id)

    # Children first: SQLite cascades only from the row that is deleted.
    db.execute(delete(TransactionItem).where(TransactionItem.transaction_id.in_(transaction_ids)))
    db.execute(delete(Payment).where(Payment.transaction_id.in_(transaction_ids)))
    db.execute(delete(StockMovement).where(StockMovement.product_id.in_(product_ids)))
    db.execute(delete(LedgerEntry).where(LedgerEntry.shop_id == shop.id))
    db.execute(delete(Transaction).where(Transaction.shop_id == shop.id))
    db.execute(delete(TransactionDraft).where(TransactionDraft.shop_id == shop.id))
    db.execute(delete(Expense).where(Expense.shop_id == shop.id))
    db.execute(delete(ProductAlias).where(ProductAlias.product_id.in_(product_ids)))
    db.execute(delete(Product).where(Product.shop_id == shop.id))
    db.execute(delete(Customer).where(Customer.shop_id == shop.id))
    db.execute(delete(Supplier).where(Supplier.shop_id == shop.id))
    db.execute(delete(SyncRecord).where(SyncRecord.shop_id == shop.id))
    db.execute(delete(AuditLog).where(AuditLog.shop_id == shop.id))
    db.commit()

    fresh = seed_demo(db)
    db.expire_all()
    return {
        "reset": True,
        "shop_id": fresh.id,
        "transactions": 0,
        "message": "Demo shop restored to its opening stock and zero balances.",
    }
