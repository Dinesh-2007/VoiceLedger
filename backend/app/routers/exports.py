from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, LedgerEntry, Product, Transaction
from ..services.common import customer_balance, get_shop, transaction_dict

router = APIRouter(prefix="/export", tags=["export"])


def _csv_response(rows: list[list], headers: list[str], filename: str) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/transactions")
def export_transactions(
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    start: datetime | None = None,
    end: datetime | None = None,
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    query = select(Transaction).where(Transaction.shop_id == shop.id)
    if start:
        query = query.where(Transaction.created_at >= start)
    if end:
        query = query.where(Transaction.created_at <= end)
    rows = list(db.scalars(query.order_by(Transaction.created_at.desc())))
    data = [transaction_dict(db, txn, detailed=True) for txn in rows]
    if format == "json":
        return {"transactions": data, "count": len(data)}
    flat = []
    for txn in data:
        flat.append(
            [
                txn["public_id"],
                txn["created_at"],
                txn["transaction_type"],
                txn["customer_name"] or txn["supplier_name"] or "",
                txn["total_paise"] / 100,
                txn["paid_amount_paise"] / 100,
                txn["outstanding_amount_paise"] / 100,
                txn["status"],
                txn["source"],
                txn["notes"] or "",
            ]
        )
    return _csv_response(
        flat,
        ["public_id", "created_at", "type", "party", "total_inr", "paid_inr", "outstanding_inr", "status", "source", "notes"],
        "voiceledger-transactions.csv",
    )


@router.get("/inventory")
def export_inventory(format: str = Query(default="csv", pattern="^(csv|json)$"), db: Session = Depends(get_db)):
    shop = get_shop(db)
    products = list(db.scalars(select(Product).where(Product.shop_id == shop.id).order_by(Product.name)))
    data = [
        {
            "name": p.name,
            "category": p.category,
            "unit": p.unit,
            "stock": float(p.current_stock),
            "cost_price_inr": p.cost_price_paise / 100,
            "selling_price_inr": p.selling_price_paise / 100,
            "inventory_value_inr": p.inventory_cost_value_paise / 100,
            "reorder_level": float(p.reorder_level),
        }
        for p in products
    ]
    if format == "json":
        return {"products": data, "count": len(data)}
    return _csv_response(
        [
            [row["name"], row["category"], row["unit"], row["stock"], row["cost_price_inr"], row["selling_price_inr"], row["inventory_value_inr"], row["reorder_level"]]
            for row in data
        ],
        ["name", "category", "unit", "stock", "cost_price_inr", "selling_price_inr", "inventory_value_inr", "reorder_level"],
        "voiceledger-inventory.csv",
    )


@router.get("/customer-ledger/{customer_id}")
def export_customer_ledger(
    customer_id: int,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    customer = db.get(Customer, customer_id)
    if customer is None or customer.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PARTY_NOT_FOUND", "message": "Customer was not found."})
    entries = list(
        db.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.customer_id == customer.id)
            .order_by(LedgerEntry.created_at, LedgerEntry.id)
        )
    )
    running = 0
    rows = []
    for entry in entries:
        running += entry.balance_change_paise
        rows.append(
            {
                "date": entry.created_at.isoformat(),
                "entry_type": entry.entry_type,
                "amount_inr": entry.amount_paise / 100,
                "change_inr": entry.balance_change_paise / 100,
                "balance_inr": running / 100,
                "description": entry.description or "",
            }
        )
    if format == "json":
        return {
            "customer": {"id": customer.id, "name": customer.name},
            "balance_inr": customer_balance(db, customer.id) / 100,
            "entries": rows,
        }
    return _csv_response(
        [[row["date"], row["entry_type"], row["amount_inr"], row["change_inr"], row["balance_inr"], row["description"]] for row in rows],
        ["date", "entry_type", "amount_inr", "change_inr", "balance_inr", "description"],
        f"voiceledger-customer-{customer.id}-ledger.csv",
    )
