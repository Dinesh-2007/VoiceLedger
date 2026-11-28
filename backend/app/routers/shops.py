from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Shop
from ..schemas import ShopCreate, ShopUpdate
from ..services.common import audit, get_shop, shop_dict

router = APIRouter(prefix="/shops", tags=["shops"])


@router.post("", status_code=201)
def create_shop(payload: ShopCreate, db: Session = Depends(get_db)):
    existing = db.scalar(select(Shop))
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"code": "SHOP_EXISTS", "message": "A shop is already set up. Update the current shop instead."},
        )
    shop = Shop(
        name=payload.name.strip(),
        owner_name=payload.owner_name.strip(),
        shop_type=payload.shop_type,
        phone=payload.phone,
        currency=payload.currency,
        preferred_language=payload.preferred_language,
        timezone="Asia/Kolkata",
        is_demo=False,
    )
    db.add(shop)
    db.commit()
    db.refresh(shop)
    return shop_dict(shop)


@router.get("/current")
def current_shop(db: Session = Depends(get_db)):
    return shop_dict(get_shop(db))


@router.patch("/current")
def update_shop(payload: ShopUpdate, db: Session = Depends(get_db)):
    shop = get_shop(db)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is not None:
            setattr(shop, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(shop)
    audit(db, shop.id, "SHOP_UPDATED", "shop", shop.id, {"fields": list(data)})
    db.commit()
    return shop_dict(shop)
