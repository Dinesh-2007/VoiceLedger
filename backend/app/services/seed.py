"""Idempotent demo shop seeding.

The demo shop starts with the exact opening stock used by the acceptance
scenario. No historical transactions are seeded by default, so every reported
number comes from operations the shopkeeper actually confirmed.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import Customer, LedgerEntry, Product, ProductAlias, Shop, Supplier
from ..utils.money import rupees_to_paise

DEMO_PRODUCTS = [
    # name, unit, stock, cost, selling, reorder, category, aliases
    ("Sugar", "kg", "20", "36", "44", "5", "Staples", ["Sakkarai", "Sarkkarai", "சர்க்கரை", "Cheeni", "चीनी", "Chakkera", "చక్కెర"]),
    ("Tea", "packet", "10", "7", "10", "3", "Beverages", ["Chai", "Tea powder", "தேநீர்", "चाय", "టీ"]),
    ("Oil", "packet", "10", "100", "150", "5", "Cooking", ["Ennai", "எண்ணெய்", "तेल", "నూనె", "Sunflower oil"]),
    ("Rice", "kg", "50", "45", "56", "10", "Staples", ["Arisi", "அரிசி", "चावल", "బియ్యం"]),
    ("Atta", "kg", "30", "30", "42", "5", "Staples", ["Wheat flour", "Godhumai maavu", "आटा", "గోధుమ పిండి"]),
    ("Toor Dal", "kg", "15", "95", "120", "5", "Staples", ["Thuvaram paruppu", "Arhar dal", "तूर दाल", "కందిపప్పు"]),
    ("Milk", "packet", "12", "22", "26", "4", "Dairy", ["Paal", "பால்", "दूध", "పాలు"]),
    ("Biscuits", "packet", "25", "8", "10", "5", "Snacks", ["Biscuit", "பிஸ்கட்", "बिस्किट", "బిస్కెట్"]),
    ("Salt", "kg", "20", "18", "25", "5", "Staples", ["Uppu", "உப்பு", "नमक", "ఉప్పు"]),
    ("Soap", "piece", "8", "25", "35", "10", "Household", ["Sabun", "சோப்பு", "साबुन", "సబ్బు"]),
]

DEMO_CUSTOMERS = ["Ramesh", "Selvi", "Kumar", "Meena", "Lakshmi"]
DEMO_SUPPLIERS = ["Kumar Traders", "Anand Distributors", "Sri Murugan Wholesale"]


def seed_demo(db: Session) -> Shop:
    shop = db.scalar(select(Shop).order_by(Shop.id))
    if shop is None:
        shop = Shop(
            name="Anand Kirana Store",
            owner_name="Anand",
            shop_type="Grocery / Kirana",
            phone=None,
            currency="INR",
            preferred_language="en",
            timezone="Asia/Kolkata",
            is_demo=True,
        )
        db.add(shop)
        db.flush()

    for name, unit, stock, cost, selling, reorder, category, aliases in DEMO_PRODUCTS:
        product = db.scalar(select(Product).where(Product.shop_id == shop.id, Product.name == name))
        if product is None:
            stock_value = Decimal(stock)
            cost_paise = rupees_to_paise(cost)
            product = Product(
                shop_id=shop.id,
                name=name,
                category=category,
                unit=unit,
                cost_price_paise=cost_paise,
                selling_price_paise=rupees_to_paise(selling),
                current_stock=stock_value,
                inventory_cost_value_paise=int(Decimal(cost_paise) * stock_value),
                reorder_level=Decimal(reorder),
                is_active=True,
            )
            db.add(product)
            db.flush()
        existing_aliases = {
            row.lower()
            for row in db.scalars(select(ProductAlias.alias).where(ProductAlias.product_id == product.id)).all()
        }
        for alias in aliases:
            if alias.lower() not in existing_aliases:
                db.add(ProductAlias(product_id=product.id, alias=alias, language="mixed"))
                existing_aliases.add(alias.lower())

    for name in DEMO_CUSTOMERS:
        if not db.scalar(select(Customer).where(Customer.shop_id == shop.id, Customer.name == name)):
            customer = Customer(shop_id=shop.id, name=name, opening_balance_paise=0)
            db.add(customer)
            db.flush()
            db.add(
                LedgerEntry(
                    shop_id=shop.id,
                    party_type="customer",
                    customer_id=customer.id,
                    entry_type="OPENING",
                    amount_paise=0,
                    balance_change_paise=0,
                    description="Demo account opened with zero balance",
                )
            )
    for name in DEMO_SUPPLIERS:
        if not db.scalar(select(Supplier).where(Supplier.shop_id == shop.id, Supplier.name == name)):
            supplier = Supplier(shop_id=shop.id, name=name, opening_balance_paise=0)
            db.add(supplier)
            db.flush()
            db.add(
                LedgerEntry(
                    shop_id=shop.id,
                    party_type="supplier",
                    supplier_id=supplier.id,
                    entry_type="OPENING",
                    amount_paise=0,
                    balance_change_paise=0,
                    description="Demo account opened with zero balance",
                )
            )

    db.commit()
    db.refresh(shop)
    return shop
