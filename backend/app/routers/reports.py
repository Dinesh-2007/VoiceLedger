from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import reports
from ..services.common import get_shop

router = APIRouter(tags=["reports"])


@router.get("/reports/sales")
def sales(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    return reports.sales_report(db, get_shop(db), start, end)


@router.get("/reports/profit")
def profit(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    return reports.profit_report(db, get_shop(db), start, end)


@router.get("/reports/cash-flow")
def cash_flow(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    return reports.cash_flow_report(db, get_shop(db), start, end)


@router.get("/reports/inventory")
def inventory(db: Session = Depends(get_db)):
    return reports.inventory_report(db, get_shop(db))


@router.get("/reports/expenses")
def expenses(start: date | None = None, end: date | None = None, db: Session = Depends(get_db)):
    return reports.expenses_report(db, get_shop(db), start, end)


@router.get("/reports/receivables")
def receivables(db: Session = Depends(get_db)):
    return reports.receivables(db, get_shop(db))


@router.get("/reports/payables")
def payables(db: Session = Depends(get_db)):
    return reports.payables(db, get_shop(db))
