from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Customer, LedgerEntry, Supplier, Transaction
from ..schemas import PartyCreate, PartyUpdate
from ..services.common import (
    audit,
    customer_balance,
    get_shop,
    party_dict,
    supplier_balance,
    transaction_dict,
)
from ..utils.money import money

router = APIRouter(tags=["khata"])


def _model(kind: str):
    return Customer if kind == "customer" else Supplier


def _ledger_rows(db: Session, shop_id: int, kind: str, party_id: int) -> list[dict]:
    field = LedgerEntry.customer_id if kind == "customer" else LedgerEntry.supplier_id
    rows = list(
        db.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.shop_id == shop_id, field == party_id)
            .order_by(LedgerEntry.created_at, LedgerEntry.id)
        )
    )
    running = 0
    output = []
    for entry in rows:
        running += entry.balance_change_paise
        txn = db.get(Transaction, entry.transaction_id) if entry.transaction_id else None
        output.append(
            {
                "id": entry.id,
                "entry_type": entry.entry_type,
                "amount_paise": entry.amount_paise,
                "balance_change_paise": entry.balance_change_paise,
                "running_balance_paise": running,
                "description": entry.description,
                "transaction_id": entry.transaction_id,
                "transaction_public_id": txn.public_id if txn else None,
                "created_at": entry.created_at.isoformat(),
            }
        )
    return output


def _list(db: Session, kind: str, search: str | None, only_balance: bool):
    shop = get_shop(db)
    model = _model(kind)
    query = select(model).where(model.shop_id == shop.id, model.is_active.is_(True))
    if search:
        term = f"%{search.strip()}%"
        query = query.where(or_(model.name.ilike(term), model.phone.ilike(term)))
    rows = list(db.scalars(query.order_by(model.name)))
    items = [party_dict(db, row, kind) for row in rows]
    if only_balance:
        items = [row for row in items if row["balance_paise"] > 0]
    items.sort(key=lambda row: row["balance_paise"], reverse=True)
    return {
        "items": items,
        "total": len(items),
        "total_balance_paise": sum(row["balance_paise"] for row in items),
        "kind": kind,
    }


def _create(db: Session, kind: str, payload: PartyCreate):
    shop = get_shop(db)
    model = _model(kind)
    existing = db.scalar(
        select(model).where(model.shop_id == shop.id, func.lower(model.name) == payload.name.strip().lower())
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"code": "PARTY_EXISTS", "message": f"A {kind} with that name already exists."},
        )
    party = model(
        shop_id=shop.id,
        name=payload.name.strip(),
        phone=payload.phone,
        address=payload.address,
        notes=payload.notes,
        opening_balance_paise=payload.opening_balance_paise,
    )
    db.add(party)
    db.flush()
    if payload.opening_balance_paise > 0:
        db.add(
            LedgerEntry(
                shop_id=shop.id,
                party_type=kind,
                customer_id=party.id if kind == "customer" else None,
                supplier_id=party.id if kind == "supplier" else None,
                entry_type="OPENING",
                amount_paise=payload.opening_balance_paise,
                balance_change_paise=payload.opening_balance_paise,
                description=f"Opening balance for {party.name}",
            )
        )
    audit(db, shop.id, f"{kind.upper()}_CREATED", kind, party.id, {"name": party.name})
    db.commit()
    db.refresh(party)
    return party_dict(db, party, kind)


def _detail(db: Session, kind: str, party_id: int):
    shop = get_shop(db)
    model = _model(kind)
    party = db.get(model, party_id)
    if party is None or party.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PARTY_NOT_FOUND", "message": f"{kind.title()} was not found."})
    data = party_dict(db, party, kind)
    field = Transaction.customer_id if kind == "customer" else Transaction.supplier_id
    transactions = list(
        db.scalars(
            select(Transaction)
            .where(field == party.id)
            .order_by(Transaction.created_at.desc())
            .limit(100)
        )
    )
    data["transactions"] = [transaction_dict(db, txn, detailed=False) for txn in transactions]
    data["ledger"] = _ledger_rows(db, shop.id, kind, party.id)
    data["statement_text"] = _statement_text(data)
    return data


def _statement_text(data: dict) -> str:
    lines = [
        f"VoiceLedger statement: {data['name']}",
        f"Outstanding balance: {money(data['balance_paise'])}",
        "",
    ]
    for entry in data["ledger"]:
        lines.append(
            f"{entry['created_at'][:10]}  {entry['entry_type']:<18}  {money(entry['balance_change_paise']):>12}  "
            f"balance {money(entry['running_balance_paise'])}"
        )
    return "\n".join(lines)


def _update(db: Session, kind: str, party_id: int, payload: PartyUpdate):
    shop = get_shop(db)
    model = _model(kind)
    party = db.get(model, party_id)
    if party is None or party.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PARTY_NOT_FOUND", "message": f"{kind.title()} was not found."})
    data = payload.model_dump(exclude_unset=True)
    if data.get("name"):
        duplicate = db.scalar(
            select(model).where(
                model.shop_id == shop.id,
                func.lower(model.name) == data["name"].strip().lower(),
                model.id != party.id,
            )
        )
        if duplicate:
            raise HTTPException(status_code=409, detail={"code": "PARTY_EXISTS", "message": "Another account uses that name."})
        party.name = data.pop("name").strip()
    for key, value in data.items():
        if key in ("phone", "address", "notes"):
            cleaned = value.strip() if isinstance(value, str) else value
            setattr(party, key, cleaned or None)
        elif value is not None:
            setattr(party, key, value)
    audit(db, shop.id, f"{kind.upper()}_UPDATED", kind, party.id, {"fields": list(payload.model_fields_set)})
    db.commit()
    db.refresh(party)
    return party_dict(db, party, kind)


@router.get("/customers")
def list_customers(
    search: str | None = None,
    with_balance: bool = False,
    db: Session = Depends(get_db),
):
    return _list(db, "customer", search, with_balance)


@router.post("/customers", status_code=201)
def create_customer(payload: PartyCreate, db: Session = Depends(get_db)):
    return _create(db, "customer", payload)


@router.get("/customers/{customer_id}")
def customer_detail(customer_id: int, db: Session = Depends(get_db)):
    return _detail(db, "customer", customer_id)


@router.patch("/customers/{customer_id}")
def update_customer(customer_id: int, payload: PartyUpdate, db: Session = Depends(get_db)):
    return _update(db, "customer", customer_id, payload)


@router.get("/customers/{customer_id}/ledger")
def customer_ledger(customer_id: int, db: Session = Depends(get_db)):
    shop = get_shop(db)
    customer = db.get(Customer, customer_id)
    if customer is None or customer.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PARTY_NOT_FOUND", "message": "Customer was not found."})
    return {
        "party": party_dict(db, customer, "customer"),
        "entries": _ledger_rows(db, shop.id, "customer", customer.id),
        "balance_paise": customer_balance(db, customer.id),
    }


@router.get("/suppliers")
def list_suppliers(
    search: str | None = None,
    with_balance: bool = False,
    db: Session = Depends(get_db),
):
    return _list(db, "supplier", search, with_balance)


@router.post("/suppliers", status_code=201)
def create_supplier(payload: PartyCreate, db: Session = Depends(get_db)):
    return _create(db, "supplier", payload)


@router.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: int, db: Session = Depends(get_db)):
    return _detail(db, "supplier", supplier_id)


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: int, payload: PartyUpdate, db: Session = Depends(get_db)):
    return _update(db, "supplier", supplier_id, payload)


@router.get("/suppliers/{supplier_id}/ledger")
def supplier_ledger(supplier_id: int, db: Session = Depends(get_db)):
    shop = get_shop(db)
    supplier = db.get(Supplier, supplier_id)
    if supplier is None or supplier.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PARTY_NOT_FOUND", "message": "Supplier was not found."})
    return {
        "party": party_dict(db, supplier, "supplier"),
        "entries": _ledger_rows(db, shop.id, "supplier", supplier.id),
        "balance_paise": supplier_balance(db, supplier.id),
    }
