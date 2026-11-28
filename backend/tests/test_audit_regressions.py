"""Regression tests for defects found in the November 2026 audit.

Each test pins a user-visible symptom so the fix cannot silently regress.
"""
from __future__ import annotations

import httpx
import pytest


def test_transaction_lists_include_payment_methods(client):
    """Home "Recent activity" and the history list showed "—" for every payment."""
    preview = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "SALE",
            "items": [{"product_id": 1, "quantity": 1}],
            "payment_method": "cash",
        },
    ).json()
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": "audit-pay-1", "confirmed": True},
    )
    for row in client.get("/api/v1/transactions").json()["items"]:
        assert "payments" in row, row
        assert row["payments"], row
        assert row["payments"][0]["method"] == "cash"
    recent = client.get("/api/v1/dashboard").json()["recent_transactions"]
    assert recent and recent[0]["payments"], recent


def test_expense_list_spans_more_than_today(client):
    """The Expenses tab lost every earlier expense at midnight."""
    from datetime import datetime, timedelta

    from app import config
    from app.database import SessionLocal
    from app.models import Expense, Shop

    today = config.shop_now().date()
    five_days_ago = today - timedelta(days=5)
    with SessionLocal() as db:
        shop = db.query(Shop).first()
        db.add(
            Expense(
                shop_id=shop.id,
                category="Rent",
                description="Shop rent",
                amount_paise=50000,
                payment_method="cash",
                expense_date=datetime.combine(five_days_ago, datetime.min.time()),
            )
        )
        db.commit()

    rows = client.get("/api/v1/expenses").json()["expenses"]
    assert any(row["description"] == "Shop rent" for row in rows), rows
    # An explicit window still narrows the result.
    scoped = client.get(
        f"/api/v1/expenses?start={five_days_ago.isoformat()}&end={five_days_ago.isoformat()}"
    ).json()["expenses"]
    assert any(row["description"] == "Shop rent" for row in scoped), scoped


def test_product_sku_can_be_cleared(client):
    """Clearing the SKU field left the old value saved."""
    product = client.get("/api/v1/products").json()["items"][0]
    updated = client.patch(
        f"/api/v1/products/{product['id']}",
        json={"sku": "OLD-SKU"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["sku"] == "OLD-SKU"
    cleared = client.patch(f"/api/v1/products/{product['id']}", json={"sku": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["sku"] is None


def test_voice_stock_adjustment_keeps_its_quantity(client, monkeypatch):
    """A spoken stock adjustment lost its quantity and looped on clarification."""
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")

    class Ok:
        status_code = 200

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"intent": "ADJUST_STOCK", "language": "en", '
                            '"items": [{"product_name": "Sugar", "quantity": null, "unit": "kg"}], '
                            '"adjustment_quantity": -2, "reason": "Damaged stock"}'
                        }
                    }
                ]
            }

    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: Ok())
    result = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Reduce sugar stock by 2 kg, damaged"},
    ).json()
    assert result["status"] == "draft", result
    assert result["resolved"]["adjustment_quantity"] == -2, result
    assert result["resolved"]["reason"] == "Damaged stock", result


def test_voice_stock_adjustment_clarification_fills_the_quantity(client):
    """Answering the adjustment question used to loop forever."""
    first = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Adjust sugar stock"},
    ).json()
    assert first["status"] == "clarification", first
    assert "quantity" in first["missing_fields"], first
    clarified = client.post(
        "/api/v1/voice/clarify",
        json={"intent": first["intent"], "answer": "3", "field": first["missing_fields"][0]},
    ).json()
    assert clarified["status"] == "draft", clarified
    assert clarified["resolved"]["adjustment_quantity"] == 3, clarified


def test_voice_partial_purchase_without_a_method_still_previews(client):
    """A partial payment with no stated method used to fail as MIXED_PAYMENT_REQUIRED."""
    result = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Bought 20 oil packets from Kumar Traders, paid 1000 rupees"},
    ).json()
    assert result["status"] == "draft", result
    assert result["preview"]["total_paise"] == 200000, result
    assert result["preview"]["outstanding_amount_paise"] == 100000, result


def test_paid_amount_is_not_read_as_a_unit_price(client):
    """"paid 1000 rupees" is the settled amount, not the price of one packet."""
    result = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Bought 20 oil packets at 100 rupees each from Kumar Traders. Paid 1000 by UPI."},
    ).json()
    assert result["status"] == "draft", result
    item = result["preview"]["items"][0]
    assert item["unit_price_paise"] == 10000, result
    assert result["preview"]["total_paise"] == 200000, result
    assert result["preview"]["paid_amount_paise"] == 100000, result


def test_voice_customer_payment_without_the_word_paid(client, catalog):
    """"payment from Ramesh" used to be unrecognised by the local parser."""
    # Ramesh needs an outstanding balance before a collection makes sense.
    sale = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "SALE",
            "customer_id": catalog["customers"]["Ramesh"]["id"],
            "items": [{"product_id": catalog["products"]["Sugar"]["id"], "quantity": 3}],
            "payment_method": "credit",
        },
    ).json()
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": sale["draft_id"], "idempotency_key": "audit-pay-ramesh", "confirmed": True},
    )

    result = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Record customer payment from Ramesh 100 rupees cash"},
    ).json()
    assert result["status"] == "draft", result
    assert result["preview"]["transaction_type"] == "CUSTOMER_PAYMENT", result
    assert result["preview"]["total_paise"] == 10000, result


def test_malformed_provider_answer_falls_back_instead_of_crashing(client, monkeypatch):
    """A 200 response with a null or empty body must not become HTTP 500."""
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")

    class Empty:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": None}}]}

    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: Empty())
    response = client.post("/api/v1/voice/interpret", json={"text": "Sold 2 kg sugar for cash."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "draft", body
    assert body["provider"] == "local", body
    assert "unavailable" in body["provider_note"], body


def test_provider_answer_without_choices_falls_back(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")

    class Odd:
        status_code = 200

        def json(self):
            return {"choices": []}

    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: Odd())
    response = client.post("/api/v1/voice/interpret", json={"text": "Sold 2 kg sugar for cash."})
    assert response.status_code == 200, response.text
    assert response.json()["provider"] == "local", response.text
