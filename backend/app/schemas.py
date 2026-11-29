"""Pydantic request/response models. All monetary values are integer paise."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .utils.money import qty


def _require_non_empty(value: str | None, field: str = "Name") -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field} cannot be empty.")
    return stripped


TransactionType = Literal[
    "SALE",
    "PURCHASE",
    "CUSTOMER_PAYMENT",
    "SUPPLIER_PAYMENT",
    "EXPENSE",
    "STOCK_ADJUSTMENT",
]

PaymentMethod = Literal["cash", "upi", "credit", "unpaid", "mixed"]
Language = Literal["en", "ta", "hi", "te", "mixed"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaymentAllocation(BaseModel):
    method: Literal["cash", "upi"]
    amount_paise: int = Field(ge=0)


class PreviewItemIn(BaseModel):
    product_id: int
    quantity: Decimal = Field(gt=0, le=Decimal("1000000"))
    unit_price_paise: int | None = Field(default=None, ge=0)
    unit: str | None = None

    @field_validator("quantity")
    @classmethod
    def normalize_quantity(cls, value: Decimal) -> Decimal:
        return qty(value)


class PreviewRequest(BaseModel):
    transaction_type: TransactionType
    items: list[PreviewItemIn] = Field(default_factory=list, max_length=100)
    customer_id: int | None = None
    supplier_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=100)
    supplier_name: str | None = Field(default=None, max_length=100)
    discount_paise: int = Field(default=0, ge=0)
    payment_method: PaymentMethod = "cash"
    amount_paid_paise: int | None = Field(default=None, ge=0)
    payments: list[PaymentAllocation] = Field(default_factory=list)
    amount_paise: int | None = Field(default=None, gt=0)
    category: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=200)
    product_id: int | None = None
    adjustment_quantity: Decimal | None = None
    reason: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=500)
    source: Literal["manual", "voice", "sync", "seed"] = "manual"
    client_operation_id: str | None = Field(default=None, max_length=100)


class ConfirmRequest(BaseModel):
    draft_id: str
    idempotency_key: str = Field(min_length=8, max_length=100)
    confirmed: bool = False
    expected_preview_hash: str | None = None


class ReversalRequest(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=100)
    reason: str | None = Field(default=None, max_length=200)
    confirmed: bool = False
    expected_preview_hash: str | None = None


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="General", max_length=60)
    sku: str | None = Field(default=None, max_length=60)
    unit: str = Field(default="unit", max_length=20)
    cost_price_paise: int = Field(default=0, ge=0)
    selling_price_paise: int = Field(default=0, ge=0)
    opening_stock: Decimal = Field(default=Decimal("0"), ge=0)
    reorder_level: Decimal = Field(default=Decimal("5"), ge=0)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    is_active: bool = True

    @field_validator("opening_stock", "reorder_level")
    @classmethod
    def normalize(cls, value: Decimal) -> Decimal:
        return qty(value)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        return _require_non_empty(value) or ""


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    sku: str | None = Field(default=None, max_length=60)
    unit: str | None = Field(default=None, max_length=20)
    cost_price_paise: int | None = Field(default=None, ge=0)
    selling_price_paise: int | None = Field(default=None, ge=0)
    reorder_level: Decimal | None = Field(default=None, ge=0)
    aliases: list[str] | None = Field(default=None, max_length=20)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str | None) -> str | None:
        return _require_non_empty(value)


class PartyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=500)
    opening_balance_paise: int = Field(default=0, ge=0)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        return _require_non_empty(value) or ""


class PartyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str | None) -> str | None:
        return _require_non_empty(value)


class ShopCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    owner_name: str = Field(default="", max_length=100)
    shop_type: str = Field(default="Grocery / Kirana", max_length=60)
    phone: str | None = Field(default=None, max_length=20)
    currency: str = Field(default="INR", max_length=3)
    preferred_language: Language = "en"

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        return _require_non_empty(value, "Shop name") or ""


class ShopUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    owner_name: str | None = Field(default=None, max_length=100)
    shop_type: str | None = Field(default=None, max_length=60)
    phone: str | None = Field(default=None, max_length=20)
    preferred_language: Language | None = None
    timezone: str | None = Field(default=None, max_length=40)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str | None) -> str | None:
        return _require_non_empty(value, "Shop name")

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        try:
            ZoneInfo(cleaned)
        except Exception as exc:
            raise ValueError("Enter a valid IANA timezone such as Asia/Kolkata.") from exc
        return cleaned


class ExpenseCreate(BaseModel):
    category: str = Field(default="Miscellaneous", max_length=40)
    description: str = Field(default="", max_length=200)
    amount_paise: int = Field(gt=0)
    payment_method: Literal["cash", "upi"] = "cash"
    expense_date: date | None = None


class VoiceInterpretRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: Language | None = None
    shop_id: int | None = None


class VoiceClarifyRequest(BaseModel):
    intent: dict[str, Any]
    answer: str = Field(min_length=1, max_length=500)
    field: str | None = None
    language: Language | None = None


class SyncOperation(BaseModel):
    client_operation_id: str = Field(min_length=8, max_length=100)
    operation_type: Literal["SALE", "PURCHASE", "CUSTOMER_PAYMENT", "SUPPLIER_PAYMENT", "EXPENSE"]
    payload: PreviewRequest
    preview_hash: str | None = None
    confirmed: bool = False


class SyncPushRequest(BaseModel):
    operations: list[SyncOperation] = Field(max_length=50)


class DateRange(BaseModel):
    start: date | None = None
    end: date | None = None


class TransactionOut(BaseModel):
    id: int
    public_id: str
    transaction_type: str
    customer_id: int | None
    supplier_id: int | None
    customer_name: str | None = None
    supplier_name: str | None = None
    subtotal_paise: int
    discount_paise: int
    total_paise: int
    paid_amount_paise: int
    outstanding_amount_paise: int
    status: str
    source: str
    reversal_of_id: int | None
    notes: str | None
    created_at: datetime
    items: list[dict[str, Any]] = Field(default_factory=list)
    payments: list[dict[str, Any]] = Field(default_factory=list)
    movements: list[dict[str, Any]] = Field(default_factory=list)
    ledger_entries: list[dict[str, Any]] = Field(default_factory=list)


class Paginated(BaseModel):
    items: list[Any]
    total: int
    limit: int
    offset: int
