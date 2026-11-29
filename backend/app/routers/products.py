from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Product, ProductAlias, StockMovement
from ..schemas import ProductCreate, ProductUpdate
from ..services.common import audit, get_shop, product_dict
from ..services.transaction_engine import _COMMIT_LOCK
from ..utils.money import line_total, qty

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products(
    search: str | None = None,
    category: str | None = None,
    status: str | None = Query(default=None, pattern="^(all|low|out|inactive)$"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    query = select(Product).where(Product.shop_id == shop.id)
    if status != "inactive":
        query = query.where(Product.is_active.is_(True))
    if status == "low":
        query = query.where(Product.current_stock <= Product.reorder_level, Product.current_stock > 0)
    elif status == "out":
        query = query.where(Product.current_stock <= 0)
    elif status == "inactive":
        query = query.where(Product.is_active.is_(False))
    if category:
        query = query.where(Product.category == category)
    if search:
        term = f"%{search.strip()}%"
        alias_ids = select(ProductAlias.product_id).where(ProductAlias.alias.ilike(term))
        query = query.where(or_(Product.name.ilike(term), Product.sku.ilike(term), Product.id.in_(alias_ids)))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = list(db.scalars(query.order_by(Product.name).limit(limit).offset(offset)))
    categories = list(
        db.scalars(
            select(Product.category)
            .where(Product.shop_id == shop.id, Product.is_active.is_(True))
            .distinct()
            .order_by(Product.category)
        )
    )
    return {
        "items": [product_dict(db, product) for product in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "categories": categories,
    }


@router.get("/low-stock")
def low_stock(db: Session = Depends(get_db)):
    shop = get_shop(db)
    rows = list(
        db.scalars(
            select(Product)
            .where(
                Product.shop_id == shop.id,
                Product.is_active.is_(True),
                Product.current_stock <= Product.reorder_level,
            )
            .order_by(Product.current_stock)
        )
    )
    return {
        "items": [product_dict(db, product) for product in rows],
        "low": [product_dict(db, p) for p in rows if p.current_stock > 0],
        "out": [product_dict(db, p) for p in rows if p.current_stock <= 0],
    }


@router.post("", status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    shop = get_shop(db)
    existing = db.scalar(
        select(Product).where(Product.shop_id == shop.id, func.lower(Product.name) == payload.name.strip().lower())
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"code": "PRODUCT_EXISTS", "message": "A product with that name already exists."},
        )
    stock = qty(payload.opening_stock)
    product = Product(
        shop_id=shop.id,
        name=payload.name.strip(),
        category=payload.category.strip() or "General",
        sku=payload.sku,
        unit=payload.unit.strip() or "unit",
        cost_price_paise=payload.cost_price_paise,
        selling_price_paise=payload.selling_price_paise,
        current_stock=stock,
        inventory_cost_value_paise=line_total(payload.cost_price_paise, stock),
        reorder_level=qty(payload.reorder_level),
        is_active=payload.is_active,
    )
    db.add(product)
    db.flush()
    if stock > 0:
        db.add(
            StockMovement(
                product_id=product.id,
                movement_type="OPENING",
                quantity_change=stock,
                stock_before=Decimal("0"),
                stock_after=stock,
                inventory_value_change_paise=product.inventory_cost_value_paise,
                reason="Opening stock",
            )
        )
    for alias in payload.aliases:
        cleaned = alias.strip()
        if cleaned:
            db.add(ProductAlias(product_id=product.id, alias=cleaned, language="mixed"))
    audit(db, shop.id, "PRODUCT_CREATED", "product", product.id, {"name": product.name})
    db.commit()
    db.refresh(product)
    return product_dict(db, product)


@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    shop = get_shop(db)
    product = db.get(Product, product_id)
    if product is None or product.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PRODUCT_NOT_FOUND", "message": "Product was not found."})
    data = product_dict(db, product)
    movements = list(
        db.scalars(
            select(StockMovement)
            .where(StockMovement.product_id == product.id)
            .order_by(StockMovement.created_at.desc())
            .limit(30)
        )
    )
    data["movements"] = [
        {
            "id": m.id,
            "movement_type": m.movement_type,
            "quantity_change": float(m.quantity_change),
            "stock_before": float(m.stock_before),
            "stock_after": float(m.stock_after),
            "inventory_value_change_paise": m.inventory_value_change_paise,
            "reason": m.reason,
            "created_at": m.created_at.isoformat(),
            "transaction_id": m.transaction_id,
        }
        for m in movements
    ]
    return data


@router.patch("/{product_id}")
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    with _COMMIT_LOCK:
        return _update_product(product_id, payload, db)


def _update_product(product_id: int, payload: ProductUpdate, db: Session):
    shop = get_shop(db)
    product = db.get(Product, product_id)
    if product is None or product.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PRODUCT_NOT_FOUND", "message": "Product was not found."})
    data = payload.model_dump(exclude_unset=True)
    aliases = data.pop("aliases", None)
    if "name" in data and data["name"]:
        duplicate = db.scalar(
            select(Product).where(
                Product.shop_id == shop.id,
                func.lower(Product.name) == data["name"].strip().lower(),
                Product.id != product.id,
            )
        )
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail={"code": "PRODUCT_EXISTS", "message": "Another product already uses that name."},
            )
        product.name = data.pop("name").strip()
    for key, value in data.items():
        # `sku` is the one field that is meaningfully nullable: clearing it in
        # the app must remove the saved value rather than silently keep it.
        if value is not None or key == "sku":
            setattr(product, key, qty(value) if key == "reorder_level" else value)
    if aliases is not None:
        db.query(ProductAlias).filter(ProductAlias.product_id == product.id).delete()
        for alias in aliases:
            cleaned = alias.strip()
            if cleaned:
                db.add(ProductAlias(product_id=product.id, alias=cleaned, language="mixed"))
    product.version += 1
    audit(db, shop.id, "PRODUCT_UPDATED", "product", product.id, {"fields": list(payload.model_fields_set)})
    db.commit()
    db.refresh(product)
    return product_dict(db, product)


@router.get("/{product_id}/movements")
def product_movements(
    product_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    shop = get_shop(db)
    product = db.get(Product, product_id)
    if product is None or product.shop_id != shop.id:
        raise HTTPException(status_code=404, detail={"code": "PRODUCT_NOT_FOUND", "message": "Product was not found."})
    rows = list(
        db.scalars(
            select(StockMovement)
            .where(StockMovement.product_id == product.id)
            .order_by(StockMovement.created_at.desc())
            .limit(limit)
        )
    )
    return {
        "product_id": product.id,
        "current_stock": float(product.current_stock),
        "unit": product.unit,
        "movements": [
            {
                "id": m.id,
                "movement_type": m.movement_type,
                "quantity_change": float(m.quantity_change),
                "stock_before": float(m.stock_before),
                "stock_after": float(m.stock_after),
                "inventory_value_change_paise": m.inventory_value_change_paise,
                "reason": m.reason,
                "transaction_id": m.transaction_id,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ],
    }
