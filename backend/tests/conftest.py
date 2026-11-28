from __future__ import annotations

import os
import tempfile
from pathlib import Path

test_directory = tempfile.TemporaryDirectory(prefix="voiceledger-pytest-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(test_directory.name) / "ledger.db")
os.environ["GROQ_API_KEY"] = ""
os.environ["DEMO_MODE"] = "true"
os.environ["APP_TIMEZONE"] = "Asia/Kolkata"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.services.seed import seed_demo


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_demo(db)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def catalog(client):
    products = {row["name"]: row for row in client.get("/api/v1/products").json()["items"]}
    customers = {row["name"]: row for row in client.get("/api/v1/customers").json()["items"]}
    suppliers = {row["name"]: row for row in client.get("/api/v1/suppliers").json()["items"]}
    return {"products": products, "customers": customers, "suppliers": suppliers}


def detail_code(response) -> str:
    payload = response.json().get("detail")
    if isinstance(payload, dict):
        return payload.get("code", "")
    return ""


def preview_and_confirm(client, payload, key):
    preview = client.post("/api/v1/transactions/preview", json=payload)
    assert preview.status_code == 200, preview.text
    draft = preview.json()
    confirmed = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": draft["draft_id"], "idempotency_key": key, "confirmed": True},
    )
    return preview, confirmed
