"""Deterministic financial reporting and grounded business insights."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..models import (
    Customer,
    Expense,
    LedgerEntry,
    Payment,
    Product,
    Shop,
    Supplier,
    SyncRecord,
    Transaction,
)
from ..utils.money import line_total, money
from .common import (
    customer_balance,
    period_bounds,
    product_dict,
    supplier_balance,
    transaction_dict,
)


def _sales_in_period(db: Session, shop_id: int, start: datetime, end: datetime) -> list[Transaction]:
    return list(
        db.scalars(
            select(Transaction)
            .where(
                Transaction.shop_id == shop_id,
                Transaction.transaction_type == "SALE",
                Transaction.status == "COMPLETED",
                Transaction.created_at >= start,
                Transaction.created_at < end,
            )
            .order_by(Transaction.created_at)
        )
    )


def _all_in_period(db: Session, shop_id: int, start: datetime, end: datetime) -> list[Transaction]:
    return list(
        db.scalars(
            select(Transaction)
            .where(
                Transaction.shop_id == shop_id,
                Transaction.status == "COMPLETED",
                Transaction.transaction_type != "REVERSAL",
                Transaction.created_at >= start,
                Transaction.created_at < end,
            )
            .order_by(Transaction.created_at)
        )
    )


def _expenses_in_period(db: Session, shop_id: int, start: datetime, end: datetime) -> list[Expense]:
    # An expense normally belongs to a transaction, and a reversed transaction
    # must not keep counting. The join is an outer join so that an expense
    # saved without a transaction is still reported instead of disappearing.
    return list(
        db.scalars(
            select(Expense)
            .outerjoin(Transaction, Expense.transaction_id == Transaction.id)
            .where(
                Expense.shop_id == shop_id,
                or_(
                    Expense.transaction_id.is_(None),
                    and_(
                        Transaction.status == "COMPLETED",
                        Transaction.transaction_type != "REVERSAL",
                    ),
                ),
                Expense.expense_date >= start,
                Expense.expense_date < end,
            )
            .order_by(Expense.expense_date)
        )
    )


def _payments_in_period(db: Session, shop_id: int, start: datetime, end: datetime) -> list[Payment]:
    return list(
        db.scalars(
            select(Payment)
            .join(Transaction, Payment.transaction_id == Transaction.id)
            .where(
                Transaction.shop_id == shop_id,
                Transaction.status == "COMPLETED",
                Transaction.transaction_type != "REVERSAL",
                Transaction.created_at >= start,
                Transaction.created_at < end,
            )
        )
    )


def sales_report(db: Session, shop: Shop, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    start_dt, end_dt = period_bounds(start, end)
    txns = _sales_in_period(db, shop.id, start_dt, end_dt)
    revenue = sum(t.total_paise for t in txns)
    discount = sum(t.discount_paise for t in txns)
    cogs = sum(item.cost_of_goods_sold_paise for t in txns for item in t.items)
    products: dict[int, dict[str, Any]] = {}
    daily: dict[str, dict[str, int]] = defaultdict(lambda: {"revenue_paise": 0, "cogs_paise": 0, "sales_count": 0})
    for txn in txns:
        day = txn.created_at.date().isoformat()
        daily[day]["revenue_paise"] += txn.total_paise
        daily[day]["cogs_paise"] += sum(item.cost_of_goods_sold_paise for item in txn.items)
        daily[day]["sales_count"] += 1
        for item in txn.items:
            row = products.setdefault(
                item.product_id,
                {
                    "product_id": item.product_id,
                    "product_name": item.product.name if item.product else f"Product #{item.product_id}",
                    "quantity": 0.0,
                    "revenue_paise": 0,
                    "cogs_paise": 0,
                    "profit_paise": 0,
                },
            )
            row["quantity"] += float(item.quantity)
            row["revenue_paise"] += item.line_total_paise
            row["cogs_paise"] += item.cost_of_goods_sold_paise
            row["profit_paise"] += item.line_total_paise - item.cost_of_goods_sold_paise
    cash = sum(p.amount_paise for t in txns for p in t.payments if p.direction == "IN" and p.method == "cash")
    upi = sum(p.amount_paise for t in txns for p in t.payments if p.direction == "IN" and p.method == "upi")
    credit = sum(t.outstanding_amount_paise for t in txns)
    return {
        "period": {"start": start_dt.date().isoformat(), "end": (end_dt - timedelta(seconds=1)).date().isoformat()},
        "revenue_paise": revenue,
        "discount_paise": discount,
        "cogs_paise": cogs,
        "gross_profit_paise": revenue - cogs,
        "sales_count": len(txns),
        "average_sale_paise": int(revenue / len(txns)) if txns else 0,
        "cash_received_paise": cash,
        "upi_received_paise": upi,
        "credit_sales_paise": credit,
        "by_product": sorted(products.values(), key=lambda row: row["revenue_paise"], reverse=True),
        "top_products": sorted(products.values(), key=lambda row: row["quantity"], reverse=True)[:5],
        "daily": [{"date": day, **values} for day, values in sorted(daily.items())],
    }


def profit_report(db: Session, shop: Shop, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    start_dt, end_dt = period_bounds(start, end)
    sales = sales_report(db, shop, start, end)
    expenses = _expenses_in_period(db, shop.id, start_dt, end_dt)
    expense_total = sum(e.amount_paise for e in expenses)
    by_category: dict[str, int] = defaultdict(int)
    for expense in expenses:
        by_category[expense.category] += expense.amount_paise
    daily_expenses: dict[str, int] = defaultdict(int)
    for expense in expenses:
        daily_expenses[expense.expense_date.date().isoformat()] += expense.amount_paise
    daily_map: dict[str, dict[str, int]] = {}
    for row in sales["daily"]:
        daily_map[row["date"]] = {
            "date": row["date"],
            "revenue_paise": row["revenue_paise"],
            "gross_profit_paise": row["revenue_paise"] - row["cogs_paise"],
            "expenses_paise": daily_expenses.get(row["date"], 0),
            "net_profit_paise": row["revenue_paise"] - row["cogs_paise"] - daily_expenses.get(row["date"], 0),
        }
    for day, value in daily_expenses.items():
        if day not in daily_map:
            daily_map[day] = {
                "date": day,
                "revenue_paise": 0,
                "gross_profit_paise": 0,
                "expenses_paise": value,
                "net_profit_paise": -value,
            }
    return {
        "period": sales["period"],
        "revenue_paise": sales["revenue_paise"],
        "cogs_paise": sales["cogs_paise"],
        "gross_profit_paise": sales["gross_profit_paise"],
        "operating_expenses_paise": expense_total,
        "net_operating_profit_paise": sales["gross_profit_paise"] - expense_total,
        "expenses_by_category": [
            {"category": category, "amount_paise": amount}
            for category, amount in sorted(by_category.items(), key=lambda item: item[1], reverse=True)
        ],
        "daily": [daily_map[day] for day in sorted(daily_map)],
        "disclaimer": "Estimated operating profit from recorded business data. Not a statutory accounting or tax calculation.",
    }


def cash_flow_report(db: Session, shop: Shop, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    start_dt, end_dt = period_bounds(start, end)
    payments = _payments_in_period(db, shop.id, start_dt, end_dt)
    cash_in = sum(p.amount_paise for p in payments if p.direction == "IN" and p.method == "cash")
    cash_out = sum(p.amount_paise for p in payments if p.direction == "OUT" and p.method == "cash")
    upi_in = sum(p.amount_paise for p in payments if p.direction == "IN" and p.method == "upi")
    upi_out = sum(p.amount_paise for p in payments if p.direction == "OUT" and p.method == "upi")
    return {
        "period": {"start": start_dt.date().isoformat(), "end": (end_dt - timedelta(seconds=1)).date().isoformat()},
        "cash_in_paise": cash_in,
        "cash_out_paise": cash_out,
        "cash_net_paise": cash_in - cash_out,
        "upi_in_paise": upi_in,
        "upi_out_paise": upi_out,
        "upi_net_paise": upi_in - upi_out,
        "net_cash_movement_paise": cash_in - cash_out + upi_in - upi_out,
        "note": "UPI amounts are recorded as reported by the shopkeeper. They are not bank-verified.",
    }


def inventory_report(db: Session, shop: Shop) -> dict[str, Any]:
    products = list(db.scalars(select(Product).where(Product.shop_id == shop.id, Product.is_active.is_(True))))
    rows = [product_dict(db, p) for p in products]
    return {
        "inventory_value_paise": sum(p.inventory_cost_value_paise for p in products),
        "retail_value_paise": sum(
            line_total(p.selling_price_paise, p.current_stock) for p in products
        ),
        "product_count": len(products),
        "low_stock_count": sum(1 for p in products if p.is_low_stock),
        "out_of_stock_count": sum(1 for p in products if p.is_out_of_stock),
        "low_stock": [row for row in rows if row["is_low_stock"]],
        "out_of_stock": [row for row in rows if row["is_out_of_stock"]],
        "products": rows,
    }


def expenses_report(db: Session, shop: Shop, start: date | None = None, end: date | None = None) -> dict[str, Any]:
    start_dt, end_dt = period_bounds(start, end)
    expenses = _expenses_in_period(db, shop.id, start_dt, end_dt)
    by_category: dict[str, int] = defaultdict(int)
    daily: dict[str, int] = defaultdict(int)
    for expense in expenses:
        by_category[expense.category] += expense.amount_paise
        daily[expense.expense_date.date().isoformat()] += expense.amount_paise
    return {
        "period": {"start": start_dt.date().isoformat(), "end": (end_dt - timedelta(seconds=1)).date().isoformat()},
        "total_paise": sum(e.amount_paise for e in expenses),
        "count": len(expenses),
        "by_category": [
            {"category": category, "amount_paise": amount}
            for category, amount in sorted(by_category.items(), key=lambda item: item[1], reverse=True)
        ],
        "daily": [{"date": day, "amount_paise": amount} for day, amount in sorted(daily.items())],
        "expenses": [
            {
                "id": e.id,
                "transaction_id": e.transaction_id,
                "category": e.category,
                "description": e.description,
                "amount_paise": e.amount_paise,
                "payment_method": e.payment_method,
                "expense_date": e.expense_date.isoformat(),
            }
            for e in sorted(expenses, key=lambda row: row.expense_date, reverse=True)
        ],
    }


def receivables(db: Session, shop: Shop) -> dict[str, Any]:
    rows = []
    for customer in db.scalars(select(Customer).where(Customer.shop_id == shop.id)):
        balance = customer_balance(db, customer.id)
        if not customer.is_active and balance == 0:
            continue
        rows.append(
            {
                "id": customer.id,
                "name": customer.name,
                "phone": customer.phone,
                "balance_paise": balance,
                "is_active": customer.is_active,
            }
        )
    rows.sort(key=lambda row: row["balance_paise"], reverse=True)
    return {
        "total_paise": sum(row["balance_paise"] for row in rows),
        "customers": rows,
        "with_balance": [row for row in rows if row["balance_paise"] > 0],
        "note": "Balances come from opening entries, credit sales, collections and reversals.",
    }


def payables(db: Session, shop: Shop) -> dict[str, Any]:
    rows = []
    for supplier in db.scalars(select(Supplier).where(Supplier.shop_id == shop.id)):
        balance = supplier_balance(db, supplier.id)
        if not supplier.is_active and balance == 0:
            continue
        rows.append(
            {
                "id": supplier.id,
                "name": supplier.name,
                "phone": supplier.phone,
                "balance_paise": balance,
                "is_active": supplier.is_active,
            }
        )
    rows.sort(key=lambda row: row["balance_paise"], reverse=True)
    return {
        "total_paise": sum(row["balance_paise"] for row in rows),
        "suppliers": rows,
        "with_balance": [row for row in rows if row["balance_paise"] > 0],
        "note": "Balances come from opening entries, unpaid purchases, payments and reversals.",
    }


def dashboard(db: Session, shop: Shop) -> dict[str, Any]:
    start_dt, end_dt = period_bounds()
    today_sales = _sales_in_period(db, shop.id, start_dt, end_dt)
    revenue = sum(t.total_paise for t in today_sales)
    cogs = sum(item.cost_of_goods_sold_paise for t in today_sales for item in t.items)
    expenses = _expenses_in_period(db, shop.id, start_dt, end_dt)
    expense_total = sum(e.amount_paise for e in expenses)
    payments = _payments_in_period(db, shop.id, start_dt, end_dt)
    cash = sum(p.amount_paise for p in payments if p.direction == "IN" and p.method == "cash")
    upi = sum(p.amount_paise for p in payments if p.direction == "IN" and p.method == "upi")
    low_stock = list(
        db.scalars(
            select(Product).where(
                Product.shop_id == shop.id,
                Product.is_active.is_(True),
                Product.current_stock <= Product.reorder_level,
            )
        )
    )
    recent = list(
        db.scalars(
            select(Transaction)
            .where(Transaction.shop_id == shop.id, Transaction.status == "COMPLETED")
            .order_by(Transaction.created_at.desc())
            .limit(8)
        )
    )
    pending = db.scalar(
        select(func.count(SyncRecord.id)).where(
            SyncRecord.shop_id == shop.id, SyncRecord.status.in_(["PENDING", "FAILED", "CONFLICT", "NEEDS_CONFIRMATION"])
        )
    )
    return {
        "shop": {"id": shop.id, "name": shop.name, "owner_name": shop.owner_name, "is_demo": shop.is_demo},
        "date": config.today(),
        "today_sales_paise": revenue,
        "today_cogs_paise": cogs,
        "today_gross_profit_paise": revenue - cogs,
        "today_expenses_paise": expense_total,
        "estimated_operating_profit_paise": revenue - cogs - expense_total,
        "cash_collected_paise": cash,
        "upi_collected_paise": upi,
        "customer_dues_paise": receivables(db, shop)["total_paise"],
        "supplier_dues_paise": payables(db, shop)["total_paise"],
        "low_stock_count": len(low_stock),
        "out_of_stock_count": sum(1 for p in low_stock if p.current_stock <= 0),
        "pending_sync_count": int(pending or 0),
        "recent_transactions": [transaction_dict(db, t, detailed=False) for t in recent],
        "insights": insights(db, shop)[:3],
    }


def _sales_between(db: Session, shop_id: int, start: datetime, end: datetime) -> list[Transaction]:
    return _sales_in_period(db, shop_id, start, end)


def insights(db: Session, shop: Shop) -> list[dict[str, Any]]:
    now = config.shop_now()
    today_start = datetime.combine(now.date(), datetime.min.time())
    products = list(db.scalars(select(Product).where(Product.shop_id == shop.id, Product.is_active.is_(True))))
    results: list[dict[str, Any]] = []

    out = [p for p in products if p.current_stock <= 0]
    low = [p for p in products if 0 < p.current_stock <= p.reorder_level]
    if out:
        results.append(
            {
                "id": "out-of-stock",
                "type": "stock",
                "severity": "critical",
                "title": f"{len(out)} product{'s' if len(out) != 1 else ''} out of stock",
                "message": ", ".join(p.name for p in out[:4]) + ("…" if len(out) > 4 else ""),
                "refs": {"product_ids": [p.id for p in out], "as_of": now.date().isoformat()},
            }
        )
    if low:
        results.append(
            {
                "id": "low-stock",
                "type": "stock",
                "severity": "warning",
                "title": f"{len(low)} product{'s' if len(low) != 1 else ''} at or below reorder level",
                "message": ", ".join(f"{p.name} ({p.current_stock:g} {p.unit})" for p in low[:4]),
                "refs": {"product_ids": [p.id for p in low], "as_of": now.date().isoformat()},
            }
        )

    rec = receivables(db, shop)
    if rec["with_balance"]:
        top = rec["with_balance"][0]
        results.append(
            {
                "id": "customer-dues",
                "type": "receivable",
                "severity": "info",
                "title": f"₹{top['balance_paise'] / 100:,.2f} to collect from {top['name']}",
                "message": f"Total customer dues are {money(rec['total_paise'])}.",
                "refs": {"customer_id": top["id"], "as_of": now.date().isoformat()},
            }
        )
    pay = payables(db, shop)
    if pay["with_balance"]:
        top = pay["with_balance"][0]
        results.append(
            {
                "id": "supplier-dues",
                "type": "payable",
                "severity": "warning",
                "title": f"₹{top['balance_paise'] / 100:,.2f} payable to {top['name']}",
                "message": f"Total supplier payables are {money(pay['total_paise'])}.",
                "refs": {"supplier_id": top["id"], "as_of": now.date().isoformat()},
            }
        )

    this_month_start = today_start.replace(day=1)
    last_month_end = this_month_start
    last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
    this_month_expenses = sum(e.amount_paise for e in _expenses_in_period(db, shop.id, this_month_start, now + timedelta(days=1)))
    last_month_expenses = sum(e.amount_paise for e in _expenses_in_period(db, shop.id, last_month_start, last_month_end))
    if last_month_expenses > 0 and this_month_expenses > last_month_expenses:
        change = (this_month_expenses - last_month_expenses) / last_month_expenses * 100
        results.append(
            {
                "id": "expense-increase",
                "type": "expense",
                "severity": "warning",
                "title": f"Expenses up {change:.0f}% this month",
                "message": f"{money(this_month_expenses)} recorded this month versus {money(last_month_expenses)} last month.",
                "refs": {
                    "start": this_month_start.date().isoformat(),
                    "end": now.date().isoformat(),
                },
            }
        )

    last7_start = today_start - timedelta(days=6)
    prev7_start = last7_start - timedelta(days=7)
    last7 = _sales_between(db, shop.id, last7_start, today_start + timedelta(days=1))
    prev7 = _sales_between(db, shop.id, prev7_start, last7_start)
    last7_total = sum(t.total_paise for t in last7)
    prev7_total = sum(t.total_paise for t in prev7)
    if prev7_total > 0:
        change = (last7_total - prev7_total) / prev7_total * 100
        results.append(
            {
                "id": "sales-trend",
                "type": "sales",
                "severity": "success" if change >= 0 else "warning",
                "title": f"Sales {'up' if change >= 0 else 'down'} {abs(change):.0f}% vs previous 7 days",
                "message": f"{money(last7_total)} in the last 7 days versus {money(prev7_total)} before that.",
                "refs": {"start": last7_start.date().isoformat(), "end": now.date().isoformat()},
            }
        )

    # Fast and slow movers from actual sales in the last 30 days.
    start30 = today_start - timedelta(days=29)
    sales30 = _sales_between(db, shop.id, start30, today_start + timedelta(days=1))
    qty_by_product: dict[int, float] = defaultdict(float)
    revenue_by_product: dict[int, int] = defaultdict(int)
    profit_by_product: dict[int, int] = defaultdict(int)
    sales_days: dict[int, set[str]] = defaultdict(set)
    for txn in sales30:
        for item in txn.items:
            qty_by_product[item.product_id] += float(item.quantity)
            revenue_by_product[item.product_id] += item.line_total_paise
            profit_by_product[item.product_id] += item.line_total_paise - item.cost_of_goods_sold_paise
            sales_days[item.product_id].add(txn.created_at.date().isoformat())
    if qty_by_product:
        top_id = max(qty_by_product, key=qty_by_product.get)
        top_product = next((p for p in products if p.id == top_id), None)
        if top_product:
            results.append(
                {
                    "id": "fast-mover",
                    "type": "product",
                    "severity": "success",
                    "title": f"{top_product.name} is your fastest mover",
                    "message": f"{qty_by_product[top_id]:g} {top_product.unit} sold in the last 30 days.",
                    "refs": {"product_id": top_id, "start": start30.date().isoformat(), "end": now.date().isoformat()},
                }
            )
        sold_ids = set(qty_by_product)
        slow = [p for p in products if p.id not in sold_ids]
        if slow:
            results.append(
                {
                    "id": "slow-movers",
                    "type": "product",
                    "severity": "info",
                    "title": f"{len(slow)} product{'s' if len(slow) != 1 else ''} had no sales in 30 days",
                    "message": ", ".join(p.name for p in slow[:5]) + ("…" if len(slow) > 5 else ""),
                    "refs": {"product_ids": [p.id for p in slow], "start": start30.date().isoformat()},
                }
            )

    # Reorder estimates only when enough actual sales history exists.
    for product in low[:3]:
        sold = qty_by_product.get(product.id, 0.0)
        days_with_sales = len(sales_days.get(product.id, set()))
        if sold > 0 and days_with_sales >= 3:
            average = sold / 30.0
            days_left = max(0.0, (float(product.current_stock) - float(product.reorder_level)) / average)
            results.append(
                {
                    "id": f"reorder-{product.id}",
                    "type": "forecast",
                    "severity": "info",
                    "title": f"About {days_left:.0f} days of {product.name} left",
                    "message": f"Estimated from {sold:g} {product.unit} sold over 30 days. This is an estimate, not a guarantee.",
                    "refs": {"product_id": product.id, "start": start30.date().isoformat()},
                }
            )
        elif product.current_stock <= product.reorder_level:
            results.append(
                {
                    "id": f"reorder-{product.id}",
                    "type": "forecast",
                    "severity": "info",
                    "title": f"{product.name} needs attention",
                    "message": "Not enough sales history to estimate reorder timing.",
                    "refs": {"product_id": product.id},
                }
            )

    if not results:
        results.append(
            {
                "id": "getting-started",
                "type": "general",
                "severity": "info",
                "title": "Start recording sales",
                "message": "Insights appear after real sales, purchases and expenses are confirmed.",
                "refs": {},
            }
        )
    return results


def alerts(db: Session, shop: Shop) -> dict[str, Any]:
    products = list(db.scalars(select(Product).where(Product.shop_id == shop.id, Product.is_active.is_(True))))
    sync_rows = list(
        db.scalars(
            select(SyncRecord)
            .where(SyncRecord.shop_id == shop.id)
            .order_by(SyncRecord.created_at.desc())
            .limit(50)
        )
    )
    return {
        "low_stock": [
            {"product_id": p.id, "name": p.name, "stock": float(p.current_stock), "unit": p.unit, "reorder_level": float(p.reorder_level)}
            for p in products
            if 0 < p.current_stock <= p.reorder_level
        ],
        "out_of_stock": [
            {"product_id": p.id, "name": p.name, "unit": p.unit}
            for p in products
            if p.current_stock <= 0
        ],
        "customer_dues": [
            row for row in receivables(db, shop)["with_balance"]
        ],
        "supplier_dues": [row for row in payables(db, shop)["with_balance"]],
        "sync": [
            {
                "id": row.id,
                "client_operation_id": row.client_operation_id,
                "status": row.status,
                "error_message": row.error_message,
                "created_at": row.created_at.isoformat(),
            }
            for row in sync_rows
            if row.status in ("PENDING", "FAILED", "CONFLICT", "NEEDS_CONFIRMATION")
        ],
        "note": "Payment reminders are shown only as outstanding balances. VoiceLedger does not invent due dates.",
    }

