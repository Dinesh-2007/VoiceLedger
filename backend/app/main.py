"""VoiceLedger API: financial writes are deterministic and require confirmation."""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, Integer, Numeric, DateTime, ForeignKey, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker, Session

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./voiceledger.db")
SHOP_TZ = ZoneInfo("Asia/Kolkata")
def shop_now(): return datetime.now(SHOP_TZ).replace(tzinfo=None)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase): pass

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    unit: Mapped[str] = mapped_column(String(30), default="unit")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    stock: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=0)
    low_stock_at: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=5)

class ShopProfile(Base):
    __tablename__ = "shop_profile"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(120), default="Anand Kirana Store")
    owner_name: Mapped[str] = mapped_column(String(100), default="")
    shop_type: Mapped[str] = mapped_column(String(50), default="Grocery / Kirana")
    language: Mapped[str] = mapped_column(String(30), default="English")

class Person(Base):
    __tablename__ = "people"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), index=True) # customer or supplier
    balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0) # positive = owed to shop

class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(20))
    person_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    payment: Mapped[str] = mapped_column(String(20), default="cash")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)
    items: Mapped[list["LineItem"]] = relationship(back_populates="transaction", cascade="all, delete-orphan")

class LineItem(Base):
    __tablename__ = "line_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    product_name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    transaction: Mapped[Transaction] = relationship(back_populates="items")

class Expense(Base):
    __tablename__ = "expenses"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

class ConfirmedKey(Base):
    __tablename__ = "confirmed_keys"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id"))

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def money(x) -> Decimal: return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def seed(db: Session):
    if db.scalar(select(func.count(Product.id))) == 0:
        db.add_all([
            Product(name="Sugar", unit="kg", price=Decimal("44"), cost=Decimal("34"), stock=Decimal("18"), low_stock_at=Decimal("5")),
            Product(name="Tea", unit="packet", price=Decimal("10"), cost=Decimal("7"), stock=Decimal("9"), low_stock_at=Decimal("4")),
            Product(name="Rice", unit="kg", price=Decimal("56"), cost=Decimal("43"), stock=Decimal("50"), low_stock_at=Decimal("10")),
            Product(name="Oil", unit="litre", price=Decimal("140"), cost=Decimal("118"), stock=Decimal("12"), low_stock_at=Decimal("5")),
        ])
        db.add_all([Person(name="Ramesh", kind="customer", balance=Decimal("5430")), Person(name="Meena", kind="customer", balance=Decimal("0")), Person(name="Kumar Traders", kind="supplier", balance=Decimal("4200"))])
    if db.get(ShopProfile, 1) is None: db.add(ShopProfile(id=1))
    db.commit()

app = FastAPI(title="VoiceLedger API", version="1.0.0", description="Shop ledger with confirmation-gated transaction writes")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Base.metadata.create_all(engine)
with SessionLocal() as db: seed(db)

class ItemIn(BaseModel): product_id: int; quantity: Decimal = Field(gt=0); unit_price: Decimal | None = Field(default=None, ge=0)
class PreviewIn(BaseModel):
    kind: Literal["sale", "purchase"]
    items: list[ItemIn] = Field(min_length=1)
    person_name: str | None = None
    payment: Literal["cash", "upi", "credit", "unpaid"] = "cash"
    paid_amount: Decimal | None = Field(default=None, ge=0)
class ProductIn(BaseModel): name: str = Field(min_length=1, max_length=100); unit: str = "unit"; price: Decimal = Field(ge=0); cost: Decimal = Field(default=0, ge=0); stock: Decimal = Field(default=0, ge=0); low_stock_at: Decimal = Field(default=5, ge=0)
class PersonIn(BaseModel): name: str = Field(min_length=1, max_length=100); kind: Literal["customer", "supplier"]
class ExpenseIn(BaseModel): title: str = Field(min_length=1, max_length=100); amount: Decimal = Field(gt=0)
class AccountPaymentIn(BaseModel): kind: Literal["customer_collection", "supplier_payment"]; person_name: str; amount: Decimal = Field(gt=0); payment: Literal["cash", "upi"] = "cash"
class IntentIn(BaseModel): text: str
class ShopProfileIn(BaseModel): name: str = Field(min_length=1, max_length=120); owner_name: str = Field(default="", max_length=100); shop_type: str = Field(default="Grocery / Kirana", max_length=50); language: Literal["English", "Hindi", "Tamil", "Telugu", "Mixed"] = "English"

def product_dict(p): return {"id":p.id,"name":p.name,"unit":p.unit,"price":float(p.price),"cost":float(p.cost),"stock":float(p.stock),"low_stock_at":float(p.low_stock_at)}
def person_dict(p): return {"id":p.id,"name":p.name,"kind":p.kind,"balance":float(p.balance)}
def txn_dict(t): return {"id":t.public_id,"kind":t.kind,"person_name":t.person_name,"total":float(t.total),"payment":t.payment,"created_at":t.created_at.isoformat(),"items":[{"product":i.product_name,"quantity":float(i.quantity),"unit_price":float(i.unit_price)} for i in t.items]}

@app.get("/api/health")
def health(): return {"status":"ok","ai_configured":bool(os.getenv("GROQ_API_KEY"))}

def shop_dict(shop: ShopProfile): return {"name":shop.name,"owner_name":shop.owner_name,"shop_type":shop.shop_type,"language":shop.language,"currency":"INR"}

@app.get("/api/shop")
def get_shop(db: Session=Depends(get_db)):
    shop=db.get(ShopProfile,1)
    return shop_dict(shop)

@app.put("/api/shop")
def update_shop(data: ShopProfileIn, db: Session=Depends(get_db)):
    shop=db.get(ShopProfile,1)
    shop.name=data.name.strip(); shop.owner_name=data.owner_name.strip(); shop.shop_type=data.shop_type; shop.language=data.language
    db.commit(); db.refresh(shop)
    return shop_dict(shop)

@app.get("/api/products")
def products(db: Session=Depends(get_db)): return [product_dict(p) for p in db.scalars(select(Product).order_by(Product.name))]

@app.post("/api/products", status_code=201)
def create_product(data: ProductIn, db: Session=Depends(get_db)):
    if db.scalar(select(Product).where(func.lower(Product.name)==data.name.lower())): raise HTTPException(409,"A product with that name already exists")
    p=Product(**data.model_dump()); db.add(p); db.commit(); db.refresh(p); return product_dict(p)

@app.put("/api/products/{product_id}")
def update_product(product_id: int, data: ProductIn, db: Session=Depends(get_db)):
    p=db.get(Product,product_id)
    if not p: raise HTTPException(404,"Product was not found")
    duplicate=db.scalar(select(Product).where(func.lower(Product.name)==data.name.lower(),Product.id!=product_id))
    if duplicate: raise HTTPException(409,"A product with that name already exists")
    for key,value in data.model_dump().items(): setattr(p,key,value)
    db.commit(); db.refresh(p); return product_dict(p)

@app.get("/api/people")
def people(kind: str | None=None, db: Session=Depends(get_db)):
    q=select(Person).order_by(Person.name)
    if kind: q=q.where(Person.kind==kind)
    return [person_dict(p) for p in db.scalars(q)]

@app.post("/api/people", status_code=201)
def create_person(data: PersonIn, db: Session=Depends(get_db)):
    if db.scalar(select(Person).where(func.lower(Person.name)==data.name.lower())): raise HTTPException(409,"That person already exists")
    p=Person(**data.model_dump()); db.add(p); db.commit(); db.refresh(p); return person_dict(p)

@app.post("/api/transactions/preview")
def preview(data: PreviewIn, db: Session=Depends(get_db)):
    details=[]; total=Decimal("0"); changes=[]
    for item in data.items:
        p=db.get(Product,item.product_id)
        if not p: raise HTTPException(404,f"Product {item.product_id} was not found")
        if data.kind=="sale" and item.quantity>p.stock: raise HTTPException(409,f"Insufficient stock for {p.name}: {p.stock} {p.unit} available")
        price=money(item.unit_price if item.unit_price is not None else (p.price if data.kind=="sale" else p.cost))
        line=money(price*item.quantity); total+=line
        details.append({"product":p.name,"product_id":p.id,"quantity":float(item.quantity),"unit":p.unit,"unit_price":float(price),"line_total":float(line)})
        changes.append({"product":p.name,"before":float(p.stock),"after":float(p.stock-item.quantity if data.kind=="sale" else p.stock+item.quantity)})
    total=money(total); paid=money(data.paid_amount if data.paid_amount is not None else (total if data.payment in ("cash","upi") else 0))
    if paid>total: raise HTTPException(422,"Payment cannot exceed the transaction total")
    if data.payment in ("cash","upi") and paid<total: raise HTTPException(422,"Choose credit or unpaid for an unpaid balance")
    return {"draft_id":str(uuid.uuid4()),"kind":data.kind,"person_name":data.person_name,"items":details,"total":float(total),"payment":data.payment,"paid_amount":float(paid),"outstanding":float(total-paid),"stock_changes":changes,"requires_confirmation":True}

@app.post("/api/transactions/{draft_id}/confirm")
def confirm(draft_id: str, data: PreviewIn, idempotency_key: str, db: Session=Depends(get_db)):
    prior=db.get(ConfirmedKey,idempotency_key)
    if prior:
        txn=db.get(Transaction,prior.transaction_id)
        raise HTTPException(409, f"This confirmation was already recorded as {txn.public_id}")
    # Recalculate against current stock and prices inside this request before writing.
    preview(data,db)
    total=Decimal("0"); items=[]
    for item in data.items:
        p=db.get(Product,item.product_id)
        price=money(item.unit_price if item.unit_price is not None else (p.price if data.kind=="sale" else p.cost))
        total+=price*item.quantity; items.append((p,item,price))
    total=money(total); paid=money(data.paid_amount if data.paid_amount is not None else (total if data.payment in ("cash","upi") else 0))
    try:
        if data.person_name:
            person=db.scalar(select(Person).where(func.lower(Person.name)==data.person_name.lower()))
            if not person:
                person=Person(name=data.person_name,kind="customer" if data.kind=="sale" else "supplier",balance=0); db.add(person); db.flush()
            expected="customer" if data.kind=="sale" else "supplier"
            if person.kind!=expected: raise HTTPException(422,"The selected account has the wrong type")
        else: person=None
        txn=Transaction(public_id="VL-"+uuid.uuid4().hex[:10].upper(),kind=data.kind,person_name=person.name if person else None,total=total,payment=data.payment)
        db.add(txn); db.flush()
        for p,item,price in items:
            p.stock=p.stock-item.quantity if data.kind=="sale" else p.stock+item.quantity
            txn.items.append(LineItem(product_id=p.id,product_name=p.name,quantity=item.quantity,unit_price=price))
        if person and data.kind=="sale": person.balance=money(person.balance+(total-paid))
        if person and data.kind=="purchase": person.balance=money(person.balance+(total-paid))
        db.add(ConfirmedKey(key=idempotency_key,transaction_id=txn.id)); db.commit(); db.refresh(txn)
        return {"transaction":txn_dict(txn),"stock_updated":True,"account_balance":float(person.balance) if person else None}
    except HTTPException: db.rollback(); raise
    except Exception as exc: db.rollback(); raise HTTPException(500,"Transaction could not be saved") from exc

@app.get("/api/transactions")
def transactions(db: Session=Depends(get_db)):
    return [txn_dict(t) for t in db.scalars(select(Transaction).order_by(Transaction.created_at.desc()).limit(100))]

@app.post("/api/accounts/payment/preview")
def account_payment_preview(data: AccountPaymentIn, db: Session=Depends(get_db)):
    person=db.scalar(select(Person).where(func.lower(Person.name)==data.person_name.strip().lower()))
    expected="customer" if data.kind=="customer_collection" else "supplier"
    if not person or person.kind!=expected: raise HTTPException(404,f"{expected.title()} account was not found")
    amount=money(data.amount)
    if amount>person.balance: raise HTTPException(422,f"Payment exceeds the outstanding balance of {money(person.balance)}")
    return {"draft_id":str(uuid.uuid4()),"kind":data.kind,"person_name":person.name,"amount":float(amount),"payment":data.payment,"balance_before":float(person.balance),"balance_after":float(money(person.balance-amount)),"requires_confirmation":True}

@app.post("/api/accounts/payment/{draft_id}/confirm")
def confirm_account_payment(draft_id: str, data: AccountPaymentIn, idempotency_key: str, db: Session=Depends(get_db)):
    prior=db.get(ConfirmedKey,idempotency_key)
    if prior:
        txn=db.get(Transaction,prior.transaction_id)
        raise HTTPException(409,f"This payment was already recorded as {txn.public_id}")
    account_payment_preview(data,db)
    person=db.scalar(select(Person).where(func.lower(Person.name)==data.person_name.strip().lower()))
    try:
        amount=money(data.amount)
        person.balance=money(person.balance-amount)
        txn=Transaction(public_id="VL-"+uuid.uuid4().hex[:10].upper(),kind=data.kind,person_name=person.name,total=amount,payment=data.payment)
        db.add(txn); db.flush(); db.add(ConfirmedKey(key=idempotency_key,transaction_id=txn.id)); db.commit(); db.refresh(txn)
        return {"transaction":txn_dict(txn),"account_balance":float(person.balance),"balance_updated":True}
    except HTTPException: db.rollback(); raise
    except Exception as exc: db.rollback(); raise HTTPException(500,"Payment could not be saved") from exc

@app.post("/api/expenses", status_code=201)
def create_expense(data: ExpenseIn, db: Session=Depends(get_db)):
    row=Expense(title=data.title,amount=money(data.amount)); db.add(row); db.commit(); db.refresh(row)
    return {"id":row.id,"title":row.title,"amount":float(row.amount),"created_at":row.created_at.isoformat()}

@app.get("/api/expenses")
def expenses(db: Session=Depends(get_db)):
    return [{"id":e.id,"title":e.title,"amount":float(e.amount),"created_at":e.created_at.isoformat()} for e in db.scalars(select(Expense).order_by(Expense.created_at.desc()))]

@app.get("/api/dashboard")
def dashboard(db: Session=Depends(get_db)):
    today=datetime.now(SHOP_TZ).date(); rows=list(db.scalars(select(Transaction).where(func.date(Transaction.created_at)==today.isoformat())))
    sales=sum((t.total for t in rows if t.kind=="sale"),Decimal("0")); purchases=sum((t.total for t in rows if t.kind=="purchase"),Decimal("0"))
    ex=db.scalar(select(func.coalesce(func.sum(Expense.amount),0)).where(func.date(Expense.created_at)==today.isoformat())) or 0
    people_rows=list(db.scalars(select(Person)))
    shop=db.get(ShopProfile,1)
    return {"shop_name":shop.name,"today_sales":float(sales),"estimated_profit":float(money(sales-purchases-ex)),"cash_collected":float(sum((t.total for t in rows if t.kind=="sale" and t.payment=="cash"),Decimal("0"))),"upi_collected":float(sum((t.total for t in rows if t.kind=="sale" and t.payment=="upi"),Decimal("0"))),"customer_dues":float(sum((p.balance for p in people_rows if p.kind=="customer"),Decimal("0"))),"supplier_dues":float(sum((p.balance for p in people_rows if p.kind=="supplier"),Decimal("0"))),"today_expenses":float(ex),"low_stock_count":db.scalar(select(func.count(Product.id)).where(Product.stock<=Product.low_stock_at)),"recent_transactions":[txn_dict(t) for t in db.scalars(select(Transaction).order_by(Transaction.created_at.desc()).limit(5))]}

@app.get("/api/reports")
def reports(db: Session=Depends(get_db)):
    tx=list(db.scalars(select(Transaction)))
    sales=sum((t.total for t in tx if t.kind=="sale"),Decimal("0")); purchases=sum((t.total for t in tx if t.kind=="purchase"),Decimal("0"))
    total_exp=db.scalar(select(func.coalesce(func.sum(Expense.amount),0))) or 0
    return {"sales":float(sales),"purchases":float(purchases),"expenses":float(total_exp),"estimated_profit":float(money(sales-purchases-total_exp)),"transaction_count":len(tx)}

def local_intent(text: str, db: Session):
    lower=text.lower(); typ="sale" if any(w in lower for w in ("sold","sell","sale","vittேன்","விற்ற")) else "purchase" if any(w in lower for w in ("bought","purchase","purchased","வாங்கின")) else None
    if not typ: return {"status":"needs_manual_entry","message":"I could not identify a sale or purchase. Choose a manual entry below.","transcript":text}
    found=[]
    for product in db.scalars(select(Product)):
        pos=lower.find(product.name.lower())
        if pos < 0: continue
        before=lower[:pos]
        matches=list(re.finditer(r"\b(\d+(?:\.\d+)?)\b",before))
        # Associate each product with the nearest preceding number. A command
        # without an explicit quantity is left for clarification.
        if not matches: continue
        quantity=Decimal(matches[-1].group(1))
        found.append((pos,product,quantity))
    found.sort(key=lambda row: row[0])
    if not found:
        return {"status":"needs_clarification","message":"Which product and quantity did you mean? Select a product to continue.","transcript":text}
    cust=re.search(r"\bto\s+([a-z][a-z ]+?)(?:\s+on credit|\s+for cash|$)",lower)
    pname=cust.group(1).strip().title() if cust else None
    payment="credit" if "credit" in lower else "upi" if "upi" in lower else "cash"
    if typ=="purchase" and payment=="cash": payment="unpaid"
    return {"status":"draft","transcript":text,"intent":{"kind":typ,"items":[{"product_id":p.id,"product_name":p.name,"quantity":float(qty),"unit":p.unit,"unit_price":float(p.price if typ=="sale" else p.cost)} for _,p,qty in found],"person_name":pname,"payment":payment},"message":"Review this draft before confirming. Nothing has been saved yet."}

@app.post("/api/voice/intent")
def voice_intent(data: IntentIn, db: Session=Depends(get_db)):
    # Structured AI is optional; no provider receives database credentials or write access.
    if not os.getenv("GROQ_API_KEY"): return local_intent(data.text,db)
    # Provider integration is deliberately explicit; malformed/unavailable responses fall back to manual parsing.
    try:
        import httpx
        names=[p.name for p in db.scalars(select(Product))]
        response=httpx.post("https://api.groq.com/openai/v1/chat/completions",timeout=20,headers={"Authorization":f"Bearer {os.environ['GROQ_API_KEY']}"},json={"model":os.getenv("GROQ_INTENT_MODEL","llama-3.3-70b-versatile"),"temperature":0,"response_format":{"type":"json_object"},"messages":[{"role":"system","content":f"Extract a transaction draft only. Return JSON: kind (sale|purchase), items (array of product and quantity), customer (optional), payment (cash|upi|credit|unpaid). Match products only from this list: {names}. Never invent prices or product names. Do not execute anything."},{"role":"user","content":data.text}]})
        response.raise_for_status(); import json
        obj=json.loads(response.json()["choices"][0]["message"]["content"])
        kind=obj.get("kind"); payment=obj.get("payment"); raw_items=obj.get("items")
        if kind not in ("sale","purchase") or payment not in ("cash","upi","credit","unpaid") or not isinstance(raw_items,list) or not raw_items:
            raise ValueError("Incomplete structured intent")
        resolved=[]
        for raw in raw_items:
            if not isinstance(raw,dict) or not isinstance(raw.get("product"),str): raise ValueError("Invalid item")
            p=db.scalar(select(Product).where(func.lower(Product.name)==raw["product"].strip().lower()))
            qty=Decimal(str(raw.get("quantity")))
            if not p or qty<=0: raise ValueError("Unknown product or invalid quantity")
            resolved.append({"product_id":p.id,"product_name":p.name,"quantity":float(qty),"unit":p.unit,"unit_price":float(p.price if kind=="sale" else p.cost)})
        return {"status":"draft","transcript":data.text,"provider":"groq","intent":{"kind":kind,"items":resolved,"person_name":obj.get("customer"),"payment":payment},"message":"Review this draft before confirming. Nothing has been saved yet."}
    except Exception: return {**local_intent(data.text,db),"provider_error":"AI unavailable; using local parser"}

@app.post("/api/voice/transcribe")
async def transcribe(audio: UploadFile=File(...)):
    api_key=os.getenv("GROQ_API_KEY")
    if not api_key: raise HTTPException(503,"Voice transcription is unavailable: GROQ_API_KEY is not configured. Use text command or manual entry.")
    payload=await audio.read()
    if len(payload)>12*1024*1024: raise HTTPException(413,"Recording exceeds the 12 MB limit")
    try:
        import httpx
        response=httpx.post("https://api.groq.com/openai/v1/audio/transcriptions",timeout=45,headers={"Authorization":f"Bearer {api_key}"},files={"file":(audio.filename or "recording.m4a",payload,audio.content_type or "audio/m4a")},data={"model":os.getenv("GROQ_TRANSCRIPTION_MODEL","whisper-large-v3-turbo"),"response_format":"json"})
        response.raise_for_status(); return {"text":response.json().get("text","")}
    except Exception: raise HTTPException(502,"Speech recognition is temporarily unavailable. Please retry or type the command.")
