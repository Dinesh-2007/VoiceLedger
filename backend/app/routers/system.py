from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..database import get_db
from ..models import Shop
from ..services import reports
from ..services.common import get_shop

router = APIRouter(tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "app": "VoiceLedger",
        "ai_configured": config.is_ai_configured(),
        "transcription_configured": config.is_transcription_configured(),
        "demo_mode": config.demo_mode(),
        "shop_configured": bool(db.scalar(select(Shop.id))),
        "timezone": str(config.timezone()),
    }


@router.get("/capabilities")
def capabilities():
    return {
        "manual_entry": True,
        "offline_manual_drafts": True,
        "voice_transcription": {
            "configured": config.is_transcription_configured(),
            "provider": config.stt_provider(),
            "model": config.stt_model() if config.is_transcription_configured() else None,
            "message": (
                "Groq Whisper is configured on the server."
                if config.is_transcription_configured()
                else "Speech recognition is not configured. Add GROQ_API_KEY on the server. Manual entry and the local text parser still work."
            ),
        },
        "ai_intent": {
            "configured": config.is_ai_configured(),
            "provider": "groq" if config.is_ai_configured() else None,
            "model": config.llm_model() if config.is_ai_configured() else None,
            "message": (
                "Groq structured intent extraction is configured."
                if config.is_ai_configured()
                else "AI intent extraction is not configured. The deterministic local parser handles common commands."
            ),
        },
        "currency": "INR",
        "timezone": str(config.timezone()),
        "languages": ["en", "ta", "hi", "te", "mixed"],
        "note": "AI providers never receive database credentials or direct write access.",
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    shop = get_shop(db)
    return reports.dashboard(db, shop)


@router.get("/insights")
def insights(db: Session = Depends(get_db)):
    shop = get_shop(db)
    return {"insights": reports.insights(db, shop)}


@router.get("/alerts")
def alerts(db: Session = Depends(get_db)):
    shop = get_shop(db)
    return reports.alerts(db, shop)
