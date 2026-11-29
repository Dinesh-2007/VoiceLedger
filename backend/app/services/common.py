"""Shared domain helpers: shop lookup, parties, units and serialization."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..models import Customer, LedgerEntry, Product, ProductAlias, Shop, Supplier, Transaction


def get_shop(db: Session) -> Shop:
    shop = db.scalar(select(Shop).order_by(Shop.id))
    if shop is None:
        raise HTTPException(status_code=404, detail={"code": "SHOP_NOT_FOUND", "message": "Set up your shop before adding records."})
    return shop


def get_customer(db: Session, shop_id: int, customer_id: int | None = None, name: str | None = None) -> Customer | None:
    if customer_id is not None:
        row = db.get(Customer, customer_id)
        if row is None or row.shop_id != shop_id:
            raise HTTPException(status_code=404, detail="Customer was not found in this shop.")
        return row
    if name:
        row = db.scalar(
            select(Customer).where(
                Customer.shop_id == shop_id,
                func.lower(Customer.name) == name.strip().lower(),
            )
        )
        return row
    return None


def get_supplier(db: Session, shop_id: int, supplier_id: int | None = None, name: str | None = None) -> Supplier | None:
    if supplier_id is not None:
        row = db.get(Supplier, supplier_id)
        if row is None or row.shop_id != shop_id:
            raise HTTPException(status_code=404, detail="Supplier was not found in this shop.")
        return row
    if name:
        row = db.scalar(
            select(Supplier).where(
                Supplier.shop_id == shop_id,
                func.lower(Supplier.name) == name.strip().lower(),
            )
        )
        return row
    return None


def customer_balance(db: Session, customer_id: int) -> int:
    value = db.scalar(
        select(func.coalesce(func.sum(LedgerEntry.balance_change_paise), 0)).where(
            LedgerEntry.customer_id == customer_id
        )
    )
    return int(value or 0)


def supplier_balance(db: Session, supplier_id: int) -> int:
    value = db.scalar(
        select(func.coalesce(func.sum(LedgerEntry.balance_change_paise), 0)).where(
            LedgerEntry.supplier_id == supplier_id
        )
    )
    return int(value or 0)


UNIT_ALIASES = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg",
    "kilograms": "kg", "கிலோ": "kg", "கிலோகிராம்": "kg", "किलो": "kg",
    "किलोग्राम": "kg", "కిలో": "kg", "కిలోల": "kg", "కిలోగ్రాములు": "kg",
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g",
    "l": "l", "lt": "l", "ltr": "l", "litre": "l", "liter": "l", "litres": "l",
    "liters": "l", "லிட்டர்": "l", "लीटर": "l", "లీటర్": "l", "లీటర్లు": "l",
    "ml": "ml", "millilitre": "ml", "milliliter": "ml",
    "packet": "packet", "packets": "packet", "pack": "packet", "packs": "packet",
    "pkt": "packet", "pkts": "packet", "பாக்கெட்": "packet", "पैकेट": "packet",
    "ప్యాకెట్": "packet", "ప్యాకెట్లు": "packet", "பாக்கெட்டுகள்": "packet",
    "piece": "piece", "pieces": "piece", "pcs": "piece", "pc": "piece",
    "dozen": "dozen", "dozens": "dozen",
    "bag": "bag", "bags": "bag", "bottle": "bottle", "bottles": "bottle",
    "box": "box", "boxes": "box", "unit": "unit", "units": "unit",
}

_MASS = {"g": Decimal("1"), "kg": Decimal("1000")}
_VOLUME = {"ml": Decimal("1"), "l": Decimal("1000")}
_COUNT = {"piece": Decimal("1"), "dozen": Decimal("12")}


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return "unit"
    return UNIT_ALIASES.get(unit.strip().lower(), unit.strip().lower())


def convert_quantity(quantity: Decimal, from_unit: str | None, to_unit: str | None) -> Decimal | None:
    source = normalize_unit(from_unit)
    target = normalize_unit(to_unit)
    if source == target:
        return quantity
    for group in (_MASS, _VOLUME, _COUNT):
        if source in group and target in group:
            return quantity * group[source] / group[target]
    return None


def product_aliases(db: Session, product: Product) -> list[str]:
    rows = db.scalars(select(ProductAlias.alias).where(ProductAlias.product_id == product.id)).all()
    return list(rows)


def product_dict(db: Session, product: Product) -> dict[str, Any]:
    average = product.average_cost_paise
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "sku": product.sku,
        "unit": product.unit,
        "cost_price_paise": product.cost_price_paise,
        "selling_price_paise": product.selling_price_paise,
        "current_stock": float(product.current_stock),
        "inventory_cost_value_paise": product.inventory_cost_value_paise,
        "average_cost_paise": average,
        "reorder_level": float(product.reorder_level),
        "is_active": product.is_active,
        "is_low_stock": product.is_low_stock,
        "is_out_of_stock": product.is_out_of_stock,
        "margin_paise": product.selling_price_paise - average,
        "aliases": product_aliases(db, product),
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }


def party_dict(db: Session, row: Customer | Supplier, kind: str) -> dict[str, Any]:
    balance = customer_balance(db, row.id) if kind == "customer" else supplier_balance(db, row.id)
    return {
        "id": row.id,
        "kind": kind,
        "name": row.name,
        "phone": row.phone,
        "address": row.address,
        "notes": row.notes,
        "opening_balance_paise": row.opening_balance_paise,
        "balance_paise": balance,
        "is_active": row.is_active,
        "created_at": row.created_at.isoformat(),
    }


def item_dict(item) -> dict[str, Any]:
    return {
        "id": item.id,
        "product_id": item.product_id,
        "product_name": item.product.name if item.product else f"Product #{item.product_id}",
        "quantity": float(item.quantity),
        "unit": item.unit,
        "unit_price_paise": item.unit_price_paise,
        "line_total_paise": item.line_total_paise,
        "unit_cost_paise": item.unit_cost_paise,
        "cost_of_goods_sold_paise": item.cost_of_goods_sold_paise,
    }


def transaction_dict(db: Session, txn: Transaction, detailed: bool = True) -> dict[str, Any]:
    customer = db.get(Customer, txn.customer_id) if txn.customer_id else None
    supplier = db.get(Supplier, txn.supplier_id) if txn.supplier_id else None
    data: dict[str, Any] = {
        "id": txn.id,
        "public_id": txn.public_id,
        "transaction_type": txn.transaction_type,
        "customer_id": txn.customer_id,
        "supplier_id": txn.supplier_id,
        "customer_name": customer.name if customer else None,
        "supplier_name": supplier.name if supplier else None,
        "subtotal_paise": txn.subtotal_paise,
        "discount_paise": txn.discount_paise,
        "total_paise": txn.total_paise,
        "paid_amount_paise": txn.paid_amount_paise,
        "outstanding_amount_paise": txn.outstanding_amount_paise,
        "status": txn.status,
        "source": txn.source,
        "reversal_of_id": txn.reversal_of_id,
        "notes": txn.notes,
        "created_at": txn.created_at.isoformat(),
    }
    # Payment methods are shown in list and dashboard rows, so they are always
    # included; only the heavier item and movement detail is opt-in.
    data["payments"] = [
        {
            "id": p.id,
            "method": p.method,
            "direction": p.direction,
            "amount_paise": p.amount_paise,
            "payment_status": p.payment_status,
        }
        for p in txn.payments
    ]
    if detailed:
        data["items"] = [item_dict(item) for item in txn.items]
        data["movements"] = [
            {
                "id": m.id,
                "product_id": m.product_id,
                "product_name": m.product.name if m.product else f"Product #{m.product_id}",
                "movement_type": m.movement_type,
                "quantity_change": float(m.quantity_change),
                "stock_before": float(m.stock_before),
                "stock_after": float(m.stock_after),
                "inventory_value_change_paise": m.inventory_value_change_paise,
                "reason": m.reason,
            }
            for m in txn.movements
        ]
        data["ledger_entries"] = [
            {
                "id": entry.id,
                "party_type": entry.party_type,
                "entry_type": entry.entry_type,
                "amount_paise": entry.amount_paise,
                "balance_change_paise": entry.balance_change_paise,
                "description": entry.description,
            }
            for entry in txn.ledger_entries
        ]
        original = db.get(Transaction, txn.reversal_of_id) if txn.reversal_of_id else None
        data["reversal_of_public_id"] = original.public_id if original else None
        if txn.transaction_type == "REVERSAL":
            reversed_txn = db.scalar(
                select(Transaction).where(Transaction.reversal_of_id == txn.id)
            )
            data["reversed_by_public_id"] = reversed_txn.public_id if reversed_txn else None
        else:
            reversed_txn = db.scalar(
                select(Transaction).where(Transaction.reversal_of_id == txn.id)
            )
            data["reversed_by_public_id"] = reversed_txn.public_id if reversed_txn else None
    return data


def public_id() -> str:
    import uuid

    return "VL-" + uuid.uuid4().hex[:10].upper()


def shop_dict(shop: Shop) -> dict[str, Any]:
    return {
        "id": shop.id,
        "name": shop.name,
        "owner_name": shop.owner_name,
        "shop_type": shop.shop_type,
        "phone": shop.phone,
        "currency": shop.currency,
        "preferred_language": shop.preferred_language,
        "timezone": shop.timezone,
        "is_demo": shop.is_demo,
        "created_at": shop.created_at.isoformat(),
        "updated_at": shop.updated_at.isoformat(),
    }


def audit(db: Session, shop_id: int, action: str, entity_type: str, entity_id: Any, metadata: dict | None = None) -> None:
    from ..models import AuditLog

    db.add(
        AuditLog(
            shop_id=shop_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            metadata_json=metadata or {},
        )
    )


def period_bounds(start=None, end=None) -> tuple:
    from datetime import datetime, time, timedelta

    today = config.shop_now().date()
    start_date = start or today
    end_date = end or today
    if isinstance(start_date, str):
        start_date = datetime.fromisoformat(start_date).date()
    if isinstance(end_date, str):
        end_date = datetime.fromisoformat(end_date).date()
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="The end date cannot be before the start date.")
    return (
        datetime.combine(start_date, time.min),
        datetime.combine(end_date + timedelta(days=1), time.min),
    )
