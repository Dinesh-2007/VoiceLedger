"""VoiceLedger FastAPI application.

Starts with no .env file and no API keys. The demo shop is seeded idempotently
on first startup. AI services are optional; all manual workflows work offline
from the provider's point of view.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config
from .database import SessionLocal, init_db
from .routers import demo, expenses, exports, parties, products, reports, shops, sync, system, transactions, voice
from .services.seed import seed_demo

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voiceledger")

init_db()
with SessionLocal() as _db:
    if config.demo_mode():
        seed_demo(_db)

app = FastAPI(
    title="VoiceLedger API",
    version="2.0.0",
    description=(
        "Voice-first inventory and financial management for Indian small shops. "
        "Financial amounts are integer paise. All writes require a preview and explicit confirmation."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

for router in (
    system.router,
    shops.router,
    products.router,
    parties.router,
    transactions.router,
    reports.router,
    expenses.router,
    voice.router,
    sync.router,
    exports.router,
    demo.router,
):
    app.include_router(router, prefix=config.API_PREFIX)


@app.get("/api/health", include_in_schema=False)
def legacy_health():
    return {"status": "ok", "app": "VoiceLedger"}


@app.get("/", include_in_schema=False)
def root():
    return {
        "app": "VoiceLedger",
        "tagline": "Speak. Track. Grow.",
        "docs": "/api/docs",
        "api": config.API_PREFIX,
    }


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for error in exc.errors():
        errors.append(
            {
                "field": ".".join(str(part) for part in error.get("loc", []) if part != "body"),
                "message": error.get("msg", "Invalid value"),
            }
        )
    first = errors[0]["message"] if errors else "Invalid request"
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "VALIDATION_ERROR", "message": first, "errors": errors}},
    )


@app.exception_handler(StarletteHTTPException)
async def http_handler(_request: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict):
        content = {"detail": exc.detail}
    else:
        content = {"detail": {"code": "HTTP_ERROR", "message": str(exc.detail)}}
    return JSONResponse(status_code=exc.status_code, content=content, headers=getattr(exc, "headers", None))


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled API error: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "code": "INTERNAL_ERROR",
                "message": "The server could not complete the request. Check transaction history before trying again.",
            }
        },
    )
