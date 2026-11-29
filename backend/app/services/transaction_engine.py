"""Deterministic transaction engine.

The AI never writes here. Every financial change goes through a preview that is
revalidated inside the commit transaction, and every confirmed write is atomic.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..models import (
    Customer,
    Expense,
    LedgerEntry,
    Payment,
    Product,
    Shop,
    StockMovement,
    Supplier,
    Transaction,
    TransactionDraft,
    TransactionItem,
)
from ..schemas import PreviewRequest
from ..utils.money import ZERO, line_total, paise, qty
from .common import (
    audit,
    convert_quantity,
    customer_balance,
    get_customer,
    get_supplier,
    normalize_unit,
    public_id,
    supplier_balance,
    transaction_dict,
)

_COMMIT_LOCK = threading.RLock()
DRAFT_TTL_MINUTES = 15


def fail(status: int, code: str, message: str, **extra: Any) -> None:
    raise HTTPException(status_code=status, detail={"code": code, "message": message, **extra})


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _request_to_intent(req: PreviewRequest) -> dict[str, Any]:
    return {
        "transaction_type": req.transaction_type,
        "items": [
            {
                "product_id": item.product_id,
                "quantity": str(qty(item.quantity)),
                "unit": item.unit,
                "unit_price_paise": item.unit_price_paise,
            }
            for item in req.items
        ],
        "customer_id": req.customer_id,
        "supplier_id": req.supplier_id,
        "customer_name": req.customer_name,
        "supplier_name": req.supplier_name,
        "discount_paise": req.discount_paise,
        "payment_method": req.payment_method,
        "amount_paid_paise": req.amount_paid_paise,
        "payments": [p.model_dump() for p in req.payments],
        "amount_paise": req.amount_paise,
        "category": req.category,
        "description": req.description,
        "product_id": req.product_id,
        "adjustment_quantity": str(req.adjustment_quantity) if req.adjustment_quantity is not None else None,
        "reason": req.reason,
        "notes": req.notes,
        "source": req.source,
        "client_operation_id": req.client_operation_id,
    }


def _intent_to_request(intent: dict[str, Any]) -> PreviewRequest:
    data = dict(intent)
    data["items"] = [
        {**item, "quantity": Decimal(str(item["quantity"]))}
        for item in intent.get("items", [])
    ]
    if data.get("adjustment_quantity") is not None:
        data["adjustment_quantity"] = Decimal(str(data["adjustment_quantity"]))
    return PreviewRequest.model_validate(data)


def _resolve_items(db: Session, shop: Shop, req: PreviewRequest) -> list[dict[str, Any]]:
    if req.transaction_type not in ("SALE", "PURCHASE"):
        return []
    if not req.items:
        fail(422, "NO_ITEMS", "Add at least one product to this transaction.")
    if len({item.product_id for item in req.items}) != len(req.items):
        fail(422, "DUPLICATE_PRODUCT", "Combine quantities for the same product into one line.")
    resolved: list[dict[str, Any]] = []
    for item in req.items:
        product = db.get(Product, item.product_id)
        if product is None or product.shop_id != shop.id:
            fail(404, "PRODUCT_NOT_FOUND", f"Product #{item.product_id} was not found in this shop.")
        if not product.is_active:
            fail(422, "PRODUCT_INACTIVE", f"{product.name} is inactive and cannot be used.")
        quantity = qty(item.quantity)
        if item.unit:
            converted = convert_quantity(quantity, item.unit, product.unit)
            if converted is None:
                fail(
                    422,
                    "UNIT_MISMATCH",
                    f"{product.name} is sold by {product.unit}. {item.unit} cannot be converted automatically.",
                )
            quantity = qty(converted)
        if quantity <= 0:
            fail(422, "INVALID_QUANTITY", "Quantity must be greater than zero.")
        if req.transaction_type == "SALE":
            price = item.unit_price_paise if item.unit_price_paise is not None else product.selling_price_paise
            unit_cost = product.average_cost_paise
            cogs = _stock_removal_value(product, quantity)
            inventory_change = -cogs
        else:
            price = item.unit_price_paise if item.unit_price_paise is not None else product.cost_price_paise
            if price <= 0:
                fail(
                    422,
                    "PURCHASE_PRICE_REQUIRED",
                    f"Enter the purchase price for {product.name}. Saved cost is not available.",
                )
            unit_cost = price
            cogs = 0
            inventory_change = line_total(price, quantity)
        if price < 0:
            fail(422, "INVALID_PRICE", "Unit price cannot be negative.")
        resolved.append(
            {
                "product": product,
                "product_id": product.id,
                "product_name": product.name,
                "quantity": quantity,
                "unit": product.unit,
                "unit_price_paise": int(price),
                "line_total_paise": line_total(int(price), quantity),
                "unit_cost_paise": int(unit_cost),
                "cost_of_goods_sold_paise": int(cogs),
                "inventory_value_change_paise": int(inventory_change),
            }
        )
    return resolved


def _stock_removal_value(product: Product, quantity: Decimal) -> int:
    if product.current_stock <= 0:
        return 0
    if quantity >= product.current_stock:
        return product.inventory_cost_value_paise
    return paise(Decimal(product.inventory_cost_value_paise) * quantity / product.current_stock)


def _payment_plan(req: PreviewRequest, total: int) -> tuple[list[dict[str, Any]], int]:
    if total <= 0:
        return [], 0
    allocations: list[dict[str, Any]] = []
    if req.payments:
        paid = sum(int(p.amount_paise) for p in req.payments)
        for allocation in req.payments:
            if allocation.amount_paise > 0:
                allocations.append({"method": allocation.method, "amount_paise": int(allocation.amount_paise)})
    else:
        paid = int(req.amount_paid_paise) if req.amount_paid_paise is not None else (
            total if req.payment_method in ("cash", "upi") else 0
        )
        if paid > 0:
            method = req.payment_method if req.payment_method in ("cash", "upi") else "cash"
            allocations.append({"method": method, "amount_paise": paid})
    if paid > total:
        fail(422, "OVERPAYMENT", "The amount paid cannot exceed the transaction total.")
    if paid < 0:
        fail(422, "INVALID_PAYMENT", "The amount paid cannot be negative.")
    if req.payment_method == "mixed" and not req.payments:
        fail(422, "MIXED_PAYMENT_REQUIRED", "Add the cash and UPI amounts for a mixed payment.")
    return allocations, paid


def _party_context(db: Session, shop: Shop, req: PreviewRequest) -> tuple[Customer | None, Supplier | None]:
    customer = get_customer(db, shop.id, req.customer_id, req.customer_name)
    supplier = get_supplier(db, shop.id, req.supplier_id, req.supplier_name)
    return customer, supplier


def build_preview(db: Session, shop: Shop, req: PreviewRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and calculate a preview. Performs no database writes."""
    kind = req.transaction_type
    intent = _request_to_intent(req)
    preview: dict[str, Any] = {
        "transaction_type": kind,
        "label": {
            "SALE": "Sale",
            "PURCHASE": "Purchase",
            "CUSTOMER_PAYMENT": "Customer payment",
            "SUPPLIER_PAYMENT": "Supplier payment",
            "EXPENSE": "Expense",
            "STOCK_ADJUSTMENT": "Stock adjustment",
        }[kind],
        "items": [],
        "subtotal_paise": 0,
        "discount_paise": 0,
        "total_paise": 0,
        "paid_amount_paise": 0,
        "outstanding_amount_paise": 0,
        "payment_method": req.payment_method,
        "payments": [],
        "stock_changes": [],
        "account_changes": [],
        "warnings": [],
        "requires_confirmation": True,
        "source": req.source,
    }

    if kind in ("SALE", "PURCHASE"):
        resolved = _resolve_items(db, shop, req)
        stock_totals: dict[int, Decimal] = {}
        for row in resolved:
            stock_totals[row["product_id"]] = stock_totals.get(row["product_id"], ZERO) + row["quantity"]
        for product_id, quantity in stock_totals.items():
            product = db.get(Product, product_id)
            if kind == "SALE" and quantity > product.current_stock:
                fail(
                    409,
                    "INSUFFICIENT_STOCK",
                    f"Only {product.current_stock} {product.unit} of {product.name} is available.",
                    product_id=product.id,
                    available=float(product.current_stock),
                )
        subtotal = sum(row["line_total_paise"] for row in resolved)
        if req.discount_paise > subtotal:
            fail(422, "DISCOUNT_TOO_LARGE", "The discount cannot be greater than the subtotal.")
        total = subtotal - req.discount_paise
        allocations, paid = _payment_plan(req, total)
        outstanding = total - paid
        customer, supplier = _party_context(db, shop, req)
        if kind == "SALE" and outstanding > 0 and customer is None:
            fail(422, "CUSTOMER_REQUIRED", "Choose a customer for the credit amount.")
        if kind == "PURCHASE" and outstanding > 0 and supplier is None:
            fail(422, "SUPPLIER_REQUIRED", "Choose a supplier for the unpaid purchase amount.")
        preview["items"] = [
            {
                "product_id": row["product_id"],
                "product_name": row["product_name"],
                "quantity": float(row["quantity"]),
                "unit": row["unit"],
                "unit_price_paise": row["unit_price_paise"],
                "line_total_paise": row["line_total_paise"],
                "unit_cost_paise": row["unit_cost_paise"],
                "cost_of_goods_sold_paise": row["cost_of_goods_sold_paise"],
            }
            for row in resolved
        ]
        preview["subtotal_paise"] = subtotal
        preview["discount_paise"] = req.discount_paise
        preview["total_paise"] = total
        preview["paid_amount_paise"] = paid
        preview["outstanding_amount_paise"] = outstanding
        preview["payments"] = allocations
        preview["stock_changes"] = [
            {
                "product_id": row["product_id"],
                "product_name": row["product_name"],
                "unit": row["unit"],
                "before": float(row["product"].current_stock),
                "after": float(
                    row["product"].current_stock - row["quantity"]
                    if kind == "SALE"
                    else row["product"].current_stock + row["quantity"]
                ),
                "quantity_change": float(-row["quantity"] if kind == "SALE" else row["quantity"]),
            }
            for row in resolved
        ]
        if customer:
            before = customer_balance(db, customer.id)
            preview["customer"] = {
                "id": customer.id,
                "name": customer.name,
                "balance_before_paise": before,
                "balance_after_paise": before + outstanding,
            }
            preview["account_changes"].append(
                {
                    "party_type": "customer",
                    "party_id": customer.id,
                    "name": customer.name,
                    "before_paise": before,
                    "change_paise": outstanding,
                    "after_paise": before + outstanding,
                }
            )
        if supplier:
            before = supplier_balance(db, supplier.id)
            preview["supplier"] = {
                "id": supplier.id,
                "name": supplier.name,
                "balance_before_paise": before,
                "balance_after_paise": before + outstanding,
            }
            preview["account_changes"].append(
                {
                    "party_type": "supplier",
                    "party_id": supplier.id,
                    "name": supplier.name,
                    "before_paise": before,
                    "change_paise": outstanding,
                    "after_paise": before + outstanding,
                }
            )
        if kind == "PURCHASE":
            preview["warnings"].append(
                "A purchase is inventory, not an operating expense. It is not subtracted from profit until the goods are sold."
            )

    elif kind in ("CUSTOMER_PAYMENT", "SUPPLIER_PAYMENT"):
        amount = int(req.amount_paise or 0)
        if amount <= 0:
            fail(422, "INVALID_AMOUNT", "Enter a payment amount greater than zero.")
        if kind == "CUSTOMER_PAYMENT":
            customer = get_customer(db, shop.id, req.customer_id, req.customer_name)
            if customer is None:
                fail(404, "CUSTOMER_NOT_FOUND", "Choose the customer who made the payment.")
            before = customer_balance(db, customer.id)
            if amount > before:
                fail(
                    422,
                    "OVERPAYMENT",
                    f"Payment exceeds {customer.name}'s outstanding balance of ₹{before / 100:,.2f}.",
                )
            after = before - amount
            preview["customer"] = {
                "id": customer.id,
                "name": customer.name,
                "balance_before_paise": before,
                "balance_after_paise": after,
            }
            preview["account_changes"].append(
                {
                    "party_type": "customer",
                    "party_id": customer.id,
                    "name": customer.name,
                    "before_paise": before,
                    "change_paise": -amount,
                    "after_paise": after,
                }
            )
        else:
            supplier = get_supplier(db, shop.id, req.supplier_id, req.supplier_name)
            if supplier is None:
                fail(404, "SUPPLIER_NOT_FOUND", "Choose the supplier who received the payment.")
            before = supplier_balance(db, supplier.id)
            if amount > before:
                fail(
                    422,
                    "OVERPAYMENT",
                    f"Payment exceeds the payable balance of ₹{before / 100:,.2f} for {supplier.name}.",
                )
            after = before - amount
            preview["supplier"] = {
                "id": supplier.id,
                "name": supplier.name,
                "balance_before_paise": before,
                "balance_after_paise": after,
            }
            preview["account_changes"].append(
                {
                    "party_type": "supplier",
                    "party_id": supplier.id,
                    "name": supplier.name,
                    "before_paise": before,
                    "change_paise": -amount,
                    "after_paise": after,
                }
            )
        preview["subtotal_paise"] = amount
        preview["total_paise"] = amount
        preview["paid_amount_paise"] = amount
        preview["payments"] = [
            {"method": req.payment_method if req.payment_method in ("cash", "upi") else "cash", "amount_paise": amount}
        ]

    elif kind == "EXPENSE":
        amount = int(req.amount_paise or 0)
        if amount <= 0:
            fail(422, "INVALID_AMOUNT", "Enter an expense amount greater than zero.")
        preview["subtotal_paise"] = amount
        preview["total_paise"] = amount
        preview["paid_amount_paise"] = amount
        preview["payments"] = [
            {"method": req.payment_method if req.payment_method in ("cash", "upi") else "cash", "amount_paise": amount}
        ]
        preview["expense"] = {
            "category": req.category or "Miscellaneous",
            "description": req.description or req.category or "Expense",
            "amount_paise": amount,
            "payment_method": req.payment_method if req.payment_method in ("cash", "upi") else "cash",
        }
        preview["warnings"].append("This reduces net operating profit. Inventory is not affected.")

    elif kind == "STOCK_ADJUSTMENT":
        product = db.get(Product, req.product_id or 0)
        if product is None or product.shop_id != shop.id:
            fail(404, "PRODUCT_NOT_FOUND", "Choose a product to adjust.")
        change = qty(req.adjustment_quantity or 0)
        if change == 0:
            fail(422, "INVALID_QUANTITY", "The adjustment quantity cannot be zero.")
        after = product.current_stock + change
        if after < 0:
            fail(409, "INSUFFICIENT_STOCK", f"{product.name} only has {product.current_stock} {product.unit} in stock.")
        if not (req.reason or "").strip():
            fail(422, "REASON_REQUIRED", "Enter a reason for the stock adjustment.")
        unit_cost = product.average_cost_paise
        value_change = -_stock_removal_value(product, -change) if change < 0 else line_total(unit_cost, change)
        preview["items"] = [
            {
                "product_id": product.id,
                "product_name": product.name,
                "quantity": float(change),
                "unit": product.unit,
                "unit_price_paise": unit_cost,
                "line_total_paise": value_change,
                "unit_cost_paise": unit_cost,
                "cost_of_goods_sold_paise": 0,
            }
        ]
        preview["stock_changes"] = [
            {
                "product_id": product.id,
                "product_name": product.name,
                "unit": product.unit,
                "before": float(product.current_stock),
                "after": float(after),
                "quantity_change": float(change),
            }
        ]
        preview["adjustment"] = {
            "product_id": product.id,
            "product_name": product.name,
            "quantity_change": float(change),
            "reason": req.reason,
        }
    else:  # pragma: no cover - schema prevents this
        fail(422, "UNSUPPORTED_TYPE", "Unsupported transaction type.")

    # The hash covers the proposed intent and every piece of state that could
    # invalidate it between preview and confirmation. Transport metadata such as
    # source/client_operation_id is excluded because it is not financial.
    hash_intent = {**intent, "source": None, "client_operation_id": None}
    state = {
        "intent": hash_intent,
        "products": {},
        "customer_balances": {},
        "supplier_balances": {},
    }
    for item in intent["items"]:
        product = db.get(Product, item["product_id"])
        if product:
            state["products"][str(product.id)] = {
                "stock": str(product.current_stock),
                "selling_price_paise": product.selling_price_paise,
                "cost_price_paise": product.cost_price_paise,
                "inventory_cost_value_paise": product.inventory_cost_value_paise,
                "version": product.version,
            }
    if req.product_id:
        product = db.get(Product, req.product_id)
        if product:
            state["products"][str(product.id)] = {
                "stock": str(product.current_stock),
                "selling_price_paise": product.selling_price_paise,
                "cost_price_paise": product.cost_price_paise,
                "inventory_cost_value_paise": product.inventory_cost_value_paise,
                "version": product.version,
            }
    customer, supplier = _party_context(db, shop, req)
    if customer:
        state["customer_balances"][str(customer.id)] = customer_balance(db, customer.id)
    if supplier:
        state["supplier_balances"][str(supplier.id)] = supplier_balance(db, supplier.id)
    preview["preview_hash"] = _hash(state)
    return intent, preview


def create_draft(db: Session, shop: Shop, req: PreviewRequest) -> dict[str, Any]:
    intent, preview = build_preview(db, shop, req)
    draft = TransactionDraft(
        id=str(uuid.uuid4()),
        shop_id=shop.id,
        proposed_intent=intent,
        validation_result=preview,
        preview_hash=preview["preview_hash"],
        status="PREVIEW",
        expires_at=config.shop_now() + timedelta(minutes=DRAFT_TTL_MINUTES),
    )
    db.add(draft)
    db.commit()
    preview["draft_id"] = draft.id
    preview["expires_at"] = draft.expires_at.isoformat()
    return preview


def _add_payment(db: Session, txn: Transaction, method: str, direction: str, amount: int) -> None:
    if amount > 0:
        db.add(
            Payment(
                transaction_id=txn.id,
                method=method,
                direction=direction,
                amount_paise=amount,
                payment_status="RECORDED",
            )
        )


def _move_stock(
    db: Session,
    txn: Transaction,
    product: Product,
    quantity_change: Decimal,
    value_change: int,
    movement_type: str,
    reason: str | None = None,
) -> None:
    before = product.current_stock
    after = qty(before + quantity_change)
    if after < 0:
        fail(409, "INSUFFICIENT_STOCK", f"{product.name} does not have enough stock for this operation.")
    value_after = product.inventory_cost_value_paise + value_change
    if value_after < 0 or (after == 0 and value_after != 0):
        fail(409, "INVENTORY_VALUE_CONFLICT", "This change cannot be reconciled with the current inventory value.")
    product.current_stock = after
    product.inventory_cost_value_paise = value_after
    product.version += 1
    db.add(
        StockMovement(
            product_id=product.id,
            transaction_id=txn.id,
            movement_type=movement_type,
            quantity_change=qty(quantity_change),
            stock_before=before,
            stock_after=after,
            inventory_value_change_paise=value_change,
            reason=reason,
        )
    )


def _ledger(
    db: Session,
    shop: Shop,
    txn: Transaction,
    party_type: str,
    party_id: int,
    entry_type: str,
    amount_paise: int,
    balance_change_paise: int,
    description: str,
) -> None:
    if balance_change_paise == 0:
        return
    db.add(
        LedgerEntry(
            shop_id=shop.id,
            party_type=party_type,
            customer_id=party_id if party_type == "customer" else None,
            supplier_id=party_id if party_type == "supplier" else None,
            transaction_id=txn.id,
            entry_type=entry_type,
            amount_paise=amount_paise,
            balance_change_paise=balance_change_paise,
            description=description,
        )
    )


def _commit_sale(db: Session, shop: Shop, req: PreviewRequest, preview: dict[str, Any]) -> Transaction:
    resolved = _resolve_items(db, shop, req)
    customer = get_customer(db, shop.id, req.customer_id, req.customer_name)
    if preview["outstanding_amount_paise"] > 0 and customer is None:
        fail(422, "CUSTOMER_REQUIRED", "Choose a customer for the credit amount.")
    txn = Transaction(
        public_id=public_id(),
        shop_id=shop.id,
        transaction_type="SALE",
        customer_id=customer.id if customer else None,
        subtotal_paise=preview["subtotal_paise"],
        discount_paise=preview["discount_paise"],
        total_paise=preview["total_paise"],
        paid_amount_paise=preview["paid_amount_paise"],
        outstanding_amount_paise=preview["outstanding_amount_paise"],
        status="COMPLETED",
        source=req.source,
        notes=req.notes,
        created_at=config.shop_now(),
    )
    db.add(txn)
    db.flush()
    for row in resolved:
        product = row["product"]
        db.add(
            TransactionItem(
                transaction_id=txn.id,
                product_id=product.id,
                quantity=row["quantity"],
                unit=row["unit"],
                unit_price_paise=row["unit_price_paise"],
                line_total_paise=row["line_total_paise"],
                unit_cost_paise=row["unit_cost_paise"],
                cost_of_goods_sold_paise=row["cost_of_goods_sold_paise"],
            )
        )
        _move_stock(
            db,
            txn,
            product,
            -row["quantity"],
            -row["cost_of_goods_sold_paise"],
            "SALE",
            f"Sale {txn.public_id}",
        )
    for allocation in preview["payments"]:
        _add_payment(db, txn, allocation["method"], "IN", allocation["amount_paise"])
    if customer and preview["outstanding_amount_paise"] > 0:
        _ledger(
            db,
            shop,
            txn,
            "customer",
            customer.id,
            "CREDIT_SALE",
            preview["total_paise"],
            preview["outstanding_amount_paise"],
            f"Credit sale {txn.public_id}",
        )
    return txn


def _commit_purchase(db: Session, shop: Shop, req: PreviewRequest, preview: dict[str, Any]) -> Transaction:
    resolved = _resolve_items(db, shop, req)
    supplier = get_supplier(db, shop.id, req.supplier_id, req.supplier_name)
    if preview["outstanding_amount_paise"] > 0 and supplier is None:
        fail(422, "SUPPLIER_REQUIRED", "Choose a supplier for the unpaid purchase amount.")
    txn = Transaction(
        public_id=public_id(),
        shop_id=shop.id,
        transaction_type="PURCHASE",
        supplier_id=supplier.id if supplier else None,
        subtotal_paise=preview["subtotal_paise"],
        discount_paise=preview["discount_paise"],
        total_paise=preview["total_paise"],
        paid_amount_paise=preview["paid_amount_paise"],
        outstanding_amount_paise=preview["outstanding_amount_paise"],
        status="COMPLETED",
        source=req.source,
        notes=req.notes,
        created_at=config.shop_now(),
    )
    db.add(txn)
    db.flush()
    for row in resolved:
        product = row["product"]
        db.add(
            TransactionItem(
                transaction_id=txn.id,
                product_id=product.id,
                quantity=row["quantity"],
                unit=row["unit"],
                unit_price_paise=row["unit_price_paise"],
                line_total_paise=row["line_total_paise"],
                unit_cost_paise=row["unit_price_paise"],
                cost_of_goods_sold_paise=0,
            )
        )
        product.cost_price_paise = row["unit_price_paise"]
        _move_stock(
            db,
            txn,
            product,
            row["quantity"],
            row["line_total_paise"],
            "PURCHASE",
            f"Purchase {txn.public_id}",
        )
    for allocation in preview["payments"]:
        _add_payment(db, txn, allocation["method"], "OUT", allocation["amount_paise"])
    if supplier and preview["outstanding_amount_paise"] > 0:
        _ledger(
            db,
            shop,
            txn,
            "supplier",
            supplier.id,
            "PURCHASE",
            preview["total_paise"],
            preview["outstanding_amount_paise"],
            f"Purchase {txn.public_id}",
        )
    return txn


def _commit_account_payment(db: Session, shop: Shop, req: PreviewRequest, preview: dict[str, Any]) -> Transaction:
    is_customer = req.transaction_type == "CUSTOMER_PAYMENT"
    party = (
        get_customer(db, shop.id, req.customer_id, req.customer_name)
        if is_customer
        else get_supplier(db, shop.id, req.supplier_id, req.supplier_name)
    )
    if party is None:
        fail(404, "PARTY_NOT_FOUND", "Choose the account for this payment.")
    amount = int(req.amount_paise or 0)
    txn = Transaction(
        public_id=public_id(),
        shop_id=shop.id,
        transaction_type=req.transaction_type,
        customer_id=party.id if is_customer else None,
        supplier_id=None if is_customer else party.id,
        subtotal_paise=amount,
        discount_paise=0,
        total_paise=amount,
        paid_amount_paise=amount,
        outstanding_amount_paise=0,
        status="COMPLETED",
        source=req.source,
        notes=req.notes,
        created_at=config.shop_now(),
    )
    db.add(txn)
    db.flush()
    method = req.payment_method if req.payment_method in ("cash", "upi") else "cash"
    _add_payment(db, txn, method, "IN" if is_customer else "OUT", amount)
    _ledger(
        db,
        shop,
        txn,
        "customer" if is_customer else "supplier",
        party.id,
        "CUSTOMER_PAYMENT" if is_customer else "SUPPLIER_PAYMENT",
        amount,
        -amount,
        f"{'Collection from' if is_customer else 'Payment to'} {party.name} ({txn.public_id})",
    )
    return txn


def _commit_expense(db: Session, shop: Shop, req: PreviewRequest, preview: dict[str, Any]) -> Transaction:
    amount = int(req.amount_paise or 0)
    method = req.payment_method if req.payment_method in ("cash", "upi") else "cash"
    txn = Transaction(
        public_id=public_id(),
        shop_id=shop.id,
        transaction_type="EXPENSE",
        subtotal_paise=amount,
        total_paise=amount,
        paid_amount_paise=amount,
        outstanding_amount_paise=0,
        status="COMPLETED",
        source=req.source,
        notes=req.notes,
        created_at=config.shop_now(),
    )
    db.add(txn)
    db.flush()
    _add_payment(db, txn, method, "OUT", amount)
    db.add(
        Expense(
            shop_id=shop.id,
            transaction_id=txn.id,
            category=req.category or "Miscellaneous",
            description=req.description or req.category or "Expense",
            amount_paise=amount,
            payment_method=method,
            expense_date=config.shop_now(),
        )
    )
    return txn


def _commit_adjustment(db: Session, shop: Shop, req: PreviewRequest, preview: dict[str, Any]) -> Transaction:
    product = db.get(Product, req.product_id or 0)
    if product is None or product.shop_id != shop.id:
        fail(404, "PRODUCT_NOT_FOUND", "Choose a product to adjust.")
    change = qty(req.adjustment_quantity or 0)
    value_change = preview["items"][0]["line_total_paise"]
    txn = Transaction(
        public_id=public_id(),
        shop_id=shop.id,
        transaction_type="STOCK_ADJUSTMENT",
        subtotal_paise=0,
        total_paise=0,
        paid_amount_paise=0,
        outstanding_amount_paise=0,
        status="COMPLETED",
        source=req.source,
        notes=req.reason,
        created_at=config.shop_now(),
    )
    db.add(txn)
    db.flush()
    _move_stock(
        db,
        txn,
        product,
        change,
        value_change,
        "ADJUSTMENT",
        req.reason or "Stock adjustment",
    )
    return txn


def confirm_draft(
    db: Session,
    shop: Shop,
    draft_id: str,
    idempotency_key: str,
    expected_preview_hash: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Confirm a preview atomically. Returns (transaction, replayed)."""
    with _COMMIT_LOCK:
        draft = db.get(TransactionDraft, draft_id)
        if draft is None or draft.shop_id != shop.id:
            fail(404, "DRAFT_NOT_FOUND", "This preview was not found. Create a new preview.")
        existing = db.scalar(select(Transaction).where(Transaction.idempotency_key == idempotency_key))
        if existing:
            if existing.shop_id != shop.id or existing.payload_hash != draft.preview_hash or draft.status != "COMMITTED":
                fail(409, "IDEMPOTENCY_CONFLICT", "This idempotency key was already used for a different transaction.")
            return transaction_dict(db, existing), True
        if draft.status != "PREVIEW":
            fail(409, "DRAFT_ALREADY_USED", "This preview has already been used. Create a new preview.")
        if draft.expires_at < config.shop_now():
            draft.status = "EXPIRED"
            db.commit()
            fail(409, "PREVIEW_EXPIRED", "This preview expired. Review a fresh preview before confirming.")
        if expected_preview_hash and expected_preview_hash != draft.preview_hash:
            fail(409, "PREVIEW_MISMATCH", "The confirmed preview does not match the stored draft.")

        req = _intent_to_request(draft.proposed_intent)
        _, fresh = build_preview(db, shop, req)
        if fresh["preview_hash"] != draft.preview_hash:
            draft.status = "STALE"
            draft.validation_result = fresh
            fresh = create_draft(db, shop, req)
            fail(
                409,
                "STALE_PREVIEW",
                "Stock, prices or account balances changed. Review the updated preview and confirm again.",
                preview=fresh,
            )

        payload_hash = draft.preview_hash
        try:
            kind = req.transaction_type
            if kind == "SALE":
                txn = _commit_sale(db, shop, req, fresh)
            elif kind == "PURCHASE":
                txn = _commit_purchase(db, shop, req, fresh)
            elif kind in ("CUSTOMER_PAYMENT", "SUPPLIER_PAYMENT"):
                txn = _commit_account_payment(db, shop, req, fresh)
            elif kind == "EXPENSE":
                txn = _commit_expense(db, shop, req, fresh)
            elif kind == "STOCK_ADJUSTMENT":
                txn = _commit_adjustment(db, shop, req, fresh)
            else:  # pragma: no cover
                fail(422, "UNSUPPORTED_TYPE", "Unsupported transaction type.")
            txn.idempotency_key = idempotency_key
            txn.payload_hash = payload_hash
            draft.status = "COMMITTED"
            audit(
                db,
                shop.id,
                "TRANSACTION_CONFIRMED",
                "transaction",
                txn.public_id,
                {"type": kind, "total_paise": txn.total_paise, "source": req.source},
            )
            db.commit()
            db.refresh(txn)
            return transaction_dict(db, txn), False
        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:  # pragma: no cover - defensive
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail={"code": "DATABASE_ERROR", "message": "The transaction could not be saved. No changes were made."},
            ) from exc


def reverse_transaction(db: Session, shop: Shop, txn_id: int, idempotency_key: str, reason: str | None = None, preview_hash: str | None = None) -> tuple[dict[str, Any], bool]:
    with _COMMIT_LOCK:
        return _reverse_locked(db, shop, txn_id, idempotency_key, reason, preview_hash)


def _reverse_locked(db: Session, shop: Shop, txn_id: int, idempotency_key: str, reason: str | None, preview_hash: str | None) -> tuple[dict[str, Any], bool]:
    existing = db.scalar(select(Transaction).where(Transaction.idempotency_key == idempotency_key))
    if existing:
        if existing.shop_id != shop.id or existing.reversal_of_id != txn_id or existing.payload_hash != preview_hash:
            fail(409, "IDEMPOTENCY_CONFLICT", "This key was used for a different transaction.")
        return transaction_dict(db, existing), True
    with _COMMIT_LOCK:
        original = db.get(Transaction, txn_id)
        if original is None or original.shop_id != shop.id:
            fail(404, "TRANSACTION_NOT_FOUND", "Transaction was not found.")
        if original.status != "COMPLETED":
            fail(409, "NOT_REVERSIBLE", "Only completed transactions can be reversed.")
        if original.transaction_type == "REVERSAL":
            fail(409, "NOT_REVERSIBLE", "A reversal cannot be reversed.")
        already = db.scalar(select(Transaction).where(Transaction.reversal_of_id == original.id))
        if already:
            fail(409, "ALREADY_REVERSED", f"This transaction was already reversed by {already.public_id}.")
        if original.transaction_type == "STOCK_ADJUSTMENT":
            fail(409, "NOT_REVERSIBLE", "Stock adjustments cannot be reversed. Record a new adjustment instead.")
        current = reversal_preview(db, shop, txn_id)
        if current["preview_hash"] != preview_hash:
            fail(409, "STALE_REVERSAL", "Review the latest reversal effects before confirming.", preview=current)

        try:
            for entry in original.ledger_entries:
                balance = customer_balance(db, entry.customer_id) if entry.party_type == "customer" else supplier_balance(db, entry.supplier_id)
                if balance - entry.balance_change_paise < 0:
                    fail(409, "NEGATIVE_BALANCE", "Reversing this entry would make the linked balance negative. Reverse the related payment first.")
            reversal = Transaction(
                public_id=public_id(),
                shop_id=shop.id,
                transaction_type="REVERSAL",
                payload_hash=preview_hash,
                customer_id=original.customer_id,
                supplier_id=original.supplier_id,
                subtotal_paise=original.subtotal_paise,
                discount_paise=original.discount_paise,
                total_paise=original.total_paise,
                paid_amount_paise=original.paid_amount_paise,
                outstanding_amount_paise=original.outstanding_amount_paise,
                status="COMPLETED",
                source="manual",
                reversal_of_id=original.id,
                notes=reason or f"Reversal of {original.public_id}",
                created_at=config.shop_now(),
                idempotency_key=idempotency_key,
            )
            db.add(reversal)
            db.flush()

            if original.transaction_type in ("SALE", "PURCHASE"):
                for item in original.items:
                    product = db.get(Product, item.product_id)
                    if product is None:
                        fail(409, "PRODUCT_MISSING", "A product on this transaction no longer exists.")
                    if original.transaction_type == "SALE":
                        change = item.quantity
                        value_change = item.cost_of_goods_sold_paise
                        movement = "REVERSAL"
                    else:
                        if product.current_stock < item.quantity:
                            fail(
                                409,
                                "INSUFFICIENT_STOCK",
                                f"Cannot reverse this purchase: {product.name} has only {product.current_stock} {product.unit} left.",
                            )
                        change = -item.quantity
                        value_change = -item.line_total_paise
                        movement = "REVERSAL"
                    _move_stock(
                        db,
                        reversal,
                        product,
                        change,
                        value_change,
                        movement,
                        f"Reversal of {original.public_id}",
                    )
                    if original.transaction_type == "PURCHASE":
                        prev_purchase = db.scalar(
                            select(TransactionItem)
                            .join(Transaction, TransactionItem.transaction_id == Transaction.id)
                            .where(
                                TransactionItem.product_id == product.id,
                                Transaction.shop_id == shop.id,
                                Transaction.transaction_type == "PURCHASE",
                                Transaction.status == "COMPLETED",
                                Transaction.id != original.id,
                            )
                            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
                        )
                        if prev_purchase is not None:
                            product.cost_price_paise = prev_purchase.unit_cost_paise
                        elif product.current_stock > 0:
                            product.cost_price_paise = product.average_cost_paise
                    db.add(
                        TransactionItem(
                            transaction_id=reversal.id,
                            product_id=item.product_id,
                            quantity=item.quantity,
                            unit=item.unit,
                            unit_price_paise=item.unit_price_paise,
                            line_total_paise=item.line_total_paise,
                            unit_cost_paise=item.unit_cost_paise,
                            cost_of_goods_sold_paise=item.cost_of_goods_sold_paise,
                        )
                    )
            for payment in original.payments:
                _add_payment(
                    db,
                    reversal,
                    payment.method,
                    "OUT" if payment.direction == "IN" else "IN",
                    payment.amount_paise,
                )
            for entry in original.ledger_entries:
                _ledger(
                    db,
                    shop,
                    reversal,
                    entry.party_type,
                    entry.customer_id if entry.party_type == "customer" else entry.supplier_id,
                    "REVERSAL",
                    entry.amount_paise,
                    -entry.balance_change_paise,
                    f"Reversal of {original.public_id}",
                )
            original.status = "REVERSED"
            audit(
                db,
                shop.id,
                "TRANSACTION_REVERSED",
                "transaction",
                original.public_id,
                {"reversal": reversal.public_id, "reason": reason},
            )
            db.commit()
            db.refresh(reversal)
            return transaction_dict(db, reversal), False
        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:  # pragma: no cover
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail={"code": "DATABASE_ERROR", "message": "The reversal could not be saved. No changes were made."},
            ) from exc


def reversal_preview(db: Session, shop: Shop, txn_id: int) -> dict[str, Any]:
    original = db.get(Transaction, txn_id)
    if original is None or original.shop_id != shop.id:
        fail(404, "TRANSACTION_NOT_FOUND", "Transaction was not found.")
    if original.status != "COMPLETED":
        fail(409, "NOT_REVERSIBLE", "Only completed transactions can be reversed.")
    if original.transaction_type in ("REVERSAL", "STOCK_ADJUSTMENT"):
        fail(409, "NOT_REVERSIBLE", "This transaction type cannot be reversed.")
    already = db.scalar(select(Transaction).where(Transaction.reversal_of_id == original.id))
    if already:
        fail(409, "ALREADY_REVERSED", f"This transaction was already reversed by {already.public_id}.")
    stock_changes = []
    for item in original.items:
        product = db.get(Product, item.product_id)
        if product:
            change = item.quantity if original.transaction_type == "SALE" else -item.quantity
            stock_changes.append(
                {
                    "product_id": product.id,
                    "product_name": product.name,
                    "unit": product.unit,
                    "before": float(product.current_stock),
                    "after": float(product.current_stock + change),
                    "quantity_change": float(change),
                }
            )
    preview = {
        "transaction": transaction_dict(db, original),
        "stock_changes": stock_changes,
        "account_changes": [
            {
                "party_type": entry.party_type,
                "entry_type": entry.entry_type,
                "balance_change_paise": -entry.balance_change_paise,
            }
            for entry in original.ledger_entries
        ],
        "warnings": [
            "A linked reversal record will be created. The original transaction is kept for audit and marked reversed."
        ],
        "requires_confirmation": True,
    }
    state = {
        "transaction_id": txn_id,
        "stock": stock_changes,
        "stock_versions": [db.get(Product, row["product_id"]).version for row in stock_changes],
        "customer": customer_balance(db, original.customer_id) if original.customer_id else None,
        "supplier": supplier_balance(db, original.supplier_id) if original.supplier_id else None,
    }
    preview["preview_hash"] = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    return preview
