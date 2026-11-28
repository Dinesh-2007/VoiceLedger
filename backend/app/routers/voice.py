from __future__ import annotations

from collections import deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import VoiceClarifyRequest, VoiceInterpretRequest
from .. import config
from ..services.common import get_shop
from ..services.intent_parser import clarify, interpret_text
from ..services.transcription import MAX_AUDIO_BYTES, transcribe_audio

router = APIRouter(prefix="/voice", tags=["voice"])
_recent: deque[float] = deque()
_gate = Lock()


def provider_budget() -> None:
    if not config.is_ai_configured():
        return
    # Deployment-level limits/auth are still needed for public hosting.
    now = monotonic()
    with _gate:
        while _recent and _recent[0] <= now - 60:
            _recent.popleft()
        if len(_recent) >= 30:
            raise HTTPException(status_code=429, detail={"code":"VOICE_BUSY", "message":"Voice requests are temporarily limited. Try again in a minute or use manual entry."})
        _recent.append(now)


@router.get("/status")
def voice_status():
    return {
        "transcription_configured": config.is_transcription_configured(),
        "ai_configured": config.is_ai_configured(),
        "stt_provider": config.stt_provider(),
        "stt_model": config.stt_model(),
        "llm_model": config.llm_model(),
        "message": (
            "Voice is ready."
            if config.is_transcription_configured()
            else "Speech recognition is not configured. Type the command or use manual entry."
        ),
    }


@router.post("/transcribe", dependencies=[Depends(provider_budget)])
async def transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
):
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    return await transcribe_audio(data, audio.filename or "recording.m4a", audio.content_type, language)


@router.post("/interpret", dependencies=[Depends(provider_budget)])
def interpret(payload: VoiceInterpretRequest, db: Session = Depends(get_db)):
    shop = get_shop(db)
    return interpret_text(db, shop, payload.text, payload.language)


@router.post("/clarify")
def clarify_intent(payload: VoiceClarifyRequest, db: Session = Depends(get_db)):
    shop = get_shop(db)
    return clarify(db, shop, payload.intent, payload.answer, payload.field)
