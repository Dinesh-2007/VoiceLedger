"""Database entities.

Money is stored as integer paise. Quantities use fixed-point NUMERIC values
with three decimal places. No binary floating point is used for money.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .config import shop_now


class Shop(Base):
    __tablename__ = "shops"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="Anand Kirana Store")
    owner_name: Mapped[str] = mapped_column(String(100), default="")
    shop_type: Mapped[str] = mapped_column(String(60), default="Grocery / Kirana")
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now, onupdate=shop_now)

    products: Mapped[list["Product"]] = relationship(back_populates="shop")
    customers: Mapped[list["Customer"]] = relationship(back_populates="shop")
    suppliers: Mapped[list["Supplier"]] = relationship(back_populates="shop")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("shop_id", "name", name="uq_product_shop_name"),
        Index("ix_products_shop_active", "shop_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    category: Mapped[str] = mapped_column(String(60), default="General")
    sku: Mapped[str | None] = mapped_column(String(60), nullable=True)
    unit: Mapped[str] = mapped_column(String(20), default="unit")
    cost_price_paise: Mapped[int] = mapped_column(Integer, default=0)
    selling_price_paise: Mapped[int] = mapped_column(Integer, default=0)
    current_stock: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=Decimal("0"))
    inventory_cost_value_paise: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=Decimal("5"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now, onupdate=shop_now)

    shop: Mapped[Shop] = relationship(back_populates="products")
    aliases: Mapped[list["ProductAlias"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )

    @property
    def is_low_stock(self) -> bool:
        return self.current_stock <= self.reorder_level

    @property
    def is_out_of_stock(self) -> bool:
        return self.current_stock <= 0

    @property
    def average_cost_paise(self) -> int:
        if self.current_stock <= 0:
            return int(self.cost_price_paise)
        return int(round(self.inventory_cost_value_paise / float(self.current_stock)))


class ProductAlias(Base):
    __tablename__ = "product_aliases"
    __table_args__ = (UniqueConstraint("product_id", "alias", name="uq_product_alias"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(100), index=True)
    language: Mapped[str] = mapped_column(String(8), default="en")

    product: Mapped[Product] = relationship(back_populates="aliases")


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("shop_id", "name", name="uq_customer_shop_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    opening_balance_paise: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    shop: Mapped[Shop] = relationship(back_populates="customers")
    ledger: Mapped[list["LedgerEntry"]] = relationship(back_populates="customer")


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("shop_id", "name", name="uq_supplier_shop_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    opening_balance_paise: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    shop: Mapped[Shop] = relationship(back_populates="suppliers")
    ledger: Mapped[list["LedgerEntry"]] = relationship(back_populates="supplier")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_shop_created", "shop_id", "created_at"),
        Index("ix_transactions_shop_type", "shop_id", "transaction_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    transaction_type: Mapped[str] = mapped_column(String(30), index=True)
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subtotal_paise: Mapped[int] = mapped_column(Integer, default=0)
    discount_paise: Mapped[int] = mapped_column(Integer, default=0)
    total_paise: Mapped[int] = mapped_column(Integer, default=0)
    paid_amount_paise: Mapped[int] = mapped_column(Integer, default=0)
    outstanding_amount_paise: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="COMPLETED", index=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reversal_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now, index=True)

    items: Mapped[list["TransactionItem"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    movements: Mapped[list["StockMovement"]] = relationship(back_populates="transaction")
    ledger_entries: Mapped[list["LedgerEntry"]] = relationship(back_populates="transaction")
    customer: Mapped[Customer | None] = relationship()
    supplier: Mapped[Supplier | None] = relationship()


class TransactionItem(Base):
    __tablename__ = "transaction_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), index=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(20))
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    line_total_paise: Mapped[int] = mapped_column(Integer)
    unit_cost_paise: Mapped[int] = mapped_column(Integer, default=0)
    cost_of_goods_sold_paise: Mapped[int] = mapped_column(Integer, default=0)

    transaction: Mapped[Transaction] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), index=True
    )
    method: Mapped[str] = mapped_column(String(10))
    direction: Mapped[str] = mapped_column(String(3))  # IN or OUT
    amount_paise: Mapped[int] = mapped_column(Integer)
    payment_status: Mapped[str] = mapped_column(String(20), default="RECORDED")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    transaction: Mapped[Transaction] = relationship(back_populates="payments")


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_stock_movements_product_created", "product_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    movement_type: Mapped[str] = mapped_column(String(30))
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    stock_before: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    stock_after: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    inventory_value_change_paise: Mapped[int] = mapped_column(Integer, default=0)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    transaction: Mapped[Transaction | None] = relationship(back_populates="movements")
    product: Mapped[Product] = relationship()


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (Index("ix_ledger_shop_party", "shop_id", "party_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    party_type: Mapped[str] = mapped_column(String(10))  # customer | supplier
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    entry_type: Mapped[str] = mapped_column(String(30))
    amount_paise: Mapped[int] = mapped_column(Integer, default=0)
    balance_change_paise: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    customer: Mapped[Customer | None] = relationship(back_populates="ledger")
    supplier: Mapped[Supplier | None] = relationship(back_populates="ledger")
    transaction: Mapped[Transaction | None] = relationship(back_populates="ledger_entries")


class Expense(Base):
    __tablename__ = "expenses"
    __table_args__ = (Index("ix_expenses_shop_date", "shop_id", "expense_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(40), default="Miscellaneous")
    description: Mapped[str] = mapped_column(String(200), default="")
    amount_paise: Mapped[int] = mapped_column(Integer)
    payment_method: Mapped[str] = mapped_column(String(10), default="cash")
    expense_date: Mapped[datetime] = mapped_column(DateTime, default=shop_now)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)

    transaction: Mapped[Transaction | None] = relationship()


class TransactionDraft(Base):
    __tablename__ = "transaction_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    proposed_intent: Mapped[dict] = mapped_column(JSON)
    validation_result: Mapped[dict] = mapped_column(JSON, default=dict)
    preview_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="PREVIEW")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)


class SyncRecord(Base):
    __tablename__ = "sync_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    client_operation_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="PENDING")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=shop_now)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
