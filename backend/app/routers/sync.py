from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import SyncPushRequest
from ..services.common import get_shop
from ..services.sync_service import push, status

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/push")
def sync_push(payload: SyncPushRequest, db: Session = Depends(get_db)):
    shop = get_shop(db)
    return push(db, shop, payload)


@router.get("/status")
def sync_status(db: Session = Depends(get_db)):
    shop = get_shop(db)
    return status(db, shop)
