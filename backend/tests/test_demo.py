from __future__ import annotations

import pytest

from conftest import preview_and_confirm


def test_demo_reset_restores_opening_stock_and_zero_balances(client):
    preview, confirmed = preview_and_confirm(
        client,
        {
            "transaction_type": "SALE",
            "items": [{"product_id": 1, "quantity": 3}],
            "customer_id": 1,
            "payment_method": "credit",
        },
        "demo-reset-sale",
    )
    assert confirmed.status_code == 200, confirmed.text
    assert client.get("/api/v1/transactions").json()["total"] == 1
    sugar = client.get("/api/v1/products/1").json()
    assert sugar["current_stock"] == 17
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 13200

    reset = client.post("/api/v1/demo/reset")
    assert reset.status_code == 200, reset.text
    assert reset.json()["transactions"] == 0

    assert client.get("/api/v1/transactions").json()["total"] == 0
    sugar = client.get("/api/v1/products/1").json()
    assert sugar["current_stock"] == 20
    assert sugar["selling_price_paise"] == 4400
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 0
    assert client.get("/api/v1/reports/sales").json()["revenue_paise"] == 0
    names = [row["name"] for row in client.get("/api/v1/customers").json()["items"]]
    assert "Ramesh" in names


def test_demo_reset_is_refused_when_demo_mode_is_off(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    response = client.post("/api/v1/demo/reset")
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "DEMO_MODE_OFF"
