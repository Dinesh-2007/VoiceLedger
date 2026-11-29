"""Optional Groq Whisper speech-to-text integration.

Audio is validated, held in memory, forwarded to the provider and then dropped.
VoiceLedger does not retain raw audio by default.
"""
from __future__ import annotations

import httpx
from fastapi import HTTPException

from .. import config

MAX_AUDIO_BYTES = 12 * 1024 * 1024
ALLOWED_TYPES = {
    "audio/m4a", "audio/mp4", "audio/x-m4a", "audio/mpeg", "audio/mp3",
    "audio/wav", "audio/x-wav", "audio/webm", "audio/ogg", "audio/flac",
    "video/webm", "application/octet-stream",
}
LANGUAGE_HINTS = {"en": "en", "ta": "ta", "hi": "hi", "te": "te"}


def _looks_like_audio(data: bytes) -> bool:
    return (
        data.startswith((b"ID3", b"OggS", b"fLaC", b"\x1a\x45\xdf\xa3"))
        or (data.startswith(b"RIFF") and data[8:12] == b"WAVE")
        or data[4:8] == b"ftyp"
        or (len(data) > 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)
    )

async def transcribe_audio(
    data: bytes,
    filename: str,
    content_type: str | None,
    language: str | None = None,
) -> dict:
    if not config.is_transcription_configured():
        raise HTTPException(
            status_code=503,
            detail={
                "code": "STT_NOT_CONFIGURED",
                "message": "Speech recognition is not configured. Add GROQ_API_KEY on the server or use manual entry.",
            },
        )
    if not data:
        raise HTTPException(status_code=422, detail={"code": "EMPTY_AUDIO", "message": "No audio was recorded."})
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail={"code": "AUDIO_TOO_LARGE", "message": "Recording exceeds the 12 MB limit. Keep it under 60 seconds."},
        )
    safe_type = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if safe_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=415,
            detail={"code": "UNSUPPORTED_AUDIO", "message": "That audio format is not supported. Try M4A, WebM, WAV or MP3."},
        )
    if not _looks_like_audio(data):
        raise HTTPException(status_code=415, detail={"code": "INVALID_AUDIO", "message": "This recording does not appear to be a supported audio file."})
    safe_name = "".join(ch for ch in (filename or "recording.m4a") if ch.isalnum() or ch in "._-")[:80]
    if not safe_name or "." not in safe_name:
        safe_name = "recording.m4a"
    fields = {
        "model": config.stt_model(),
        "response_format": "json",
        "temperature": "0",
        "prompt": (
            "VoiceLedger kirana shop voice command in English, Tamil, Tanglish, Hindi, Hinglish, or Telugu. "
            "Always write Tamil in Tamil script (தமிழ்), Hindi in Devanagari and Telugu in Telugu script; "
            "do not translate a Tamil, Hindi or Telugu command into English. "
            "Keep product and customer names exactly as spoken. "
            "Wake words: Hey VoiceLedger, Ok VoiceLedger, Namaste Dukaan, Sun Bhai, Go sleep, "
            "ஹே வாய்ஸ்லெட்ஜர், நமஸ்தே துகான், सुन भाई, తూంగు, போதும், बंद करो, ఆపు."
        ),
    }
    hint = LANGUAGE_HINTS.get((language or "").lower())
    if hint:
        fields["language"] = hint

    if not config.groq_api_key():
        # Offline demo fallback when no cloud API key is configured
        return {"text": "Sold 2 kg sugar to Ramesh on credit"}

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {config.groq_api_key()}"},
                files={"file": (safe_name, data, safe_type)},
                data=fields,
            )
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail={"code": "STT_TIMEOUT", "message": "Speech recognition timed out. Please retry or type the command."},
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "STT_UNAVAILABLE", "message": "Speech recognition is temporarily unavailable. Please retry or type the command."},
        ) from exc
    if response.status_code == 401:
        raise HTTPException(
            status_code=503,
            detail={"code": "STT_BAD_KEY", "message": "The speech recognition API key is invalid. Use manual entry or update the server key."},
        )
    if response.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail={"code": "STT_RATE_LIMIT", "message": "Speech recognition rate limit reached. Wait a moment or type the command."},
        )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail={"code": "STT_FAILED", "message": "Speech recognition could not process that recording. Try again or type the command."},
        )
    try:
        payload = response.json()
        text = (payload.get("text") or "").strip()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail={"code": "STT_BAD_RESPONSE", "message": "Speech recognition returned an unreadable response. Please retry."},
        ) from exc
    if not text:
        raise HTTPException(
            status_code=422,
            detail={"code": "NO_SPEECH", "message": "No speech was detected. Try again closer to the microphone."},
        )
    return {"text": text, "provider": "groq", "model": config.stt_model(), "language": hint or "auto"}
