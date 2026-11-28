"""Offline outbox synchronization.

The server always revalidates an operation. If stock, prices or balances changed
since the client previewed it, the operation is not committed; it is marked
NEEDS_CONFIRMATION and the fresh preview is returned.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import Shop, SyncRecord, Transaction
from ..schemas import SyncPushRequest
from .common import transaction_dict
from .transaction_engine import _COMMIT_LOCK, confirm_draft, create_draft


def _payload_hash(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def push(db: Session, shop: Shop, request: SyncPushRequest) -> dict[str, Any]:
    with _COMMIT_LOCK:
        return _push_locked(db, shop, request)


def _push_locked(db: Session, shop: Shop, request: SyncPushRequest) -> dict[str, Any]:
    results = []
    for op in request.operations:
        record = db.scalar(select(SyncRecord).where(SyncRecord.client_operation_id == op.client_operation_id))
        digest = _payload_hash(op.payload)
        if op.operation_type != op.payload.transaction_type or (record and (record.shop_id != shop.id or record.payload_hash != digest)):
            results.append({"client_operation_id": op.client_operation_id, "status": "CONFLICT",
                            "error": {"code": "IDEMPOTENCY_CONFLICT", "message": "The queued operation does not match its original payload."}})
            continue
        if record:
            txn = db.scalar(select(Transaction).where(Transaction.idempotency_key == op.client_operation_id))
        else:
            txn = None
        if record and txn and txn.shop_id == shop.id:
            record.status = "SYNCED"
            record.processed_at = record.processed_at or config.shop_now()
            record.error_message = None
            db.commit()
            results.append(
                {
                    "client_operation_id": op.client_operation_id,
                    "status": "SYNCED",
                    "transaction": transaction_dict(db, txn) if txn else None,
                    "duplicate": True,
                }
            )
            continue
        if record is None:
            record = SyncRecord(
                shop_id=shop.id,
                client_operation_id=op.client_operation_id,
                payload_hash=digest,
                status="PENDING",
            )
            db.add(record)
            db.flush()
        payload = op.payload.model_copy(update={"source": "sync", "client_operation_id": op.client_operation_id})
        try:
            preview = create_draft(db, shop, payload)
            if op.preview_hash and op.preview_hash != preview["preview_hash"]:
                record.status = "NEEDS_CONFIRMATION"
                record.error_message = "Stock, prices or balances changed. Review the fresh preview."
                db.commit()
                results.append(
                    {
                        "client_operation_id": op.client_operation_id,
                        "status": "NEEDS_CONFIRMATION",
                        "preview": preview,
                        "message": "The transaction changed while offline. Review and confirm the fresh preview.",
                    }
                )
                continue
            if not op.confirmed or not op.preview_hash:
                record.status = "NEEDS_CONFIRMATION"
                record.error_message = "Client confirmation is required."
                db.commit()
                results.append(
                    {
                        "client_operation_id": op.client_operation_id,
                        "status": "NEEDS_CONFIRMATION",
                        "preview": preview,
                    }
                )
                continue
            txn, replayed = confirm_draft(db, shop, preview["draft_id"], op.client_operation_id)
            record.status = "SYNCED"
            record.processed_at = config.shop_now()
            record.error_message = None
            db.commit()
            results.append(
                {
                    "client_operation_id": op.client_operation_id,
                    "status": "SYNCED",
                    "transaction": txn,
                    "duplicate": replayed,
                }
            )
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            code = detail.get("code", "SYNC_ERROR")
            record.status = "NEEDS_CONFIRMATION" if code == "STALE_PREVIEW" else "CONFLICT"
            record.error_message = detail.get("message", "Synchronization failed.")
            db.commit()
            results.append(
                {
                    "client_operation_id": op.client_operation_id,
                    "status": record.status,
                    "error": detail,
                    "preview": detail.get("preview"),
                }
            )
    return {
        "results": results,
        "synced": sum(1 for row in results if row["status"] == "SYNCED"),
        "needs_confirmation": sum(1 for row in results if row["status"] == "NEEDS_CONFIRMATION"),
        "failed": sum(1 for row in results if row["status"] == "CONFLICT"),
    }


def status(db: Session, shop: Shop) -> dict[str, Any]:
    rows = list(
        db.scalars(
            select(SyncRecord).where(SyncRecord.shop_id == shop.id).order_by(SyncRecord.created_at.desc()).limit(100)
        )
    )
    return {
        "records": [
            {
                "id": row.id,
                "client_operation_id": row.client_operation_id,
                "status": row.status,
                "error_message": row.error_message,
                "created_at": row.created_at.isoformat(),
                "processed_at": row.processed_at.isoformat() if row.processed_at else None,
            }
            for row in rows
        ],
        "pending": sum(1 for row in rows if row.status in ("PENDING", "FAILED", "CONFLICT", "NEEDS_CONFIRMATION")),
    }
