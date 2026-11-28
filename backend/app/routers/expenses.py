from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..services import reports
from ..services.common import get_shop

router = APIRouter(prefix="/expenses", tags=["expenses"])

CATEGORIES = ["Rent", "Electricity", "Transport", "Wages", "Packaging", "Maintenance", "Miscellaneous"]


@router.get("")
def list_expenses(
    start: date | None = None,
    end: date | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    # The list backs the app's "Recent expenses", so it must span more than
    # today; the report view still defaults to today through /reports/expenses.
    if start is None and end is None:
        start = date.fromisoformat(config.today()) - timedelta(days=30)
    report = reports.expenses_report(db, shop, start, end)
    rows = report["expenses"]
    if category:
        rows = [row for row in rows if row["category"].lower() == category.lower()]
    return {
        **report,
        "expenses": rows,
        "categories": CATEGORIES,
    }


@router.get("/categories")
def categories():
    return {"categories": CATEGORIES}
