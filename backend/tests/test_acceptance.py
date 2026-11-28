"""The hackathon acceptance scenario, end to end through the voice API.

Every command goes through the real pipeline: text -> intent -> preview ->
explicit confirmation -> ledger. The final figures are asserted exactly.
"""
from __future__ import annotations


def say_and_confirm(client, text: str, key: str) -> dict:
    interpreted = client.post("/api/v1/voice/interpret", json={"text": text})
    assert interpreted.status_code == 200, interpreted.text
    body = interpreted.json()
    assert body["status"] == "draft", body
    preview = body["preview"]
    confirmed = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": key, "confirmed": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["transaction"]


def test_full_acceptance_scenario(client):
    first = say_and_confirm(
        client,
        "Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu.",
        "acceptance-1",
    )
    assert first["transaction_type"] == "SALE"
    assert first["total_paise"] == 9800
    assert first["outstanding_amount_paise"] == 9800
    assert first["payments"] == []

    second = say_and_confirm(
        client,
        "Bought 20 oil packets at 100 rupees each from Kumar Traders. Paid 1000 by UPI.",
        "acceptance-2",
    )
    assert second["transaction_type"] == "PURCHASE"
    assert second["total_paise"] == 200000
    assert second["paid_amount_paise"] == 100000
    assert second["outstanding_amount_paise"] == 100000

    third = say_and_confirm(client, "Sold 5 oil packets for 150 each, cash.", "acceptance-3")
    assert third["transaction_type"] == "SALE"
    assert third["total_paise"] == 75000

    fourth = say_and_confirm(client, "Paid 500 rupees electricity bill in cash.", "acceptance-4")
    assert fourth["transaction_type"] == "EXPENSE"
    assert fourth["total_paise"] == 50000

    fifth = say_and_confirm(client, "Ramesh paid 50 rupees through UPI.", "acceptance-5")
    assert fifth["transaction_type"] == "CUSTOMER_PAYMENT"
    assert fifth["total_paise"] == 5000

    sales = client.get("/api/v1/reports/sales").json()
    assert sales["revenue_paise"] == 84800
    assert sales["cogs_paise"] == 57900
    assert sales["gross_profit_paise"] == 26900
    assert sales["sales_count"] == 2

    profit = client.get("/api/v1/reports/profit").json()
    assert profit["revenue_paise"] == 84800
    assert profit["cogs_paise"] == 57900
    assert profit["gross_profit_paise"] == 26900
    assert profit["operating_expenses_paise"] == 50000
    assert profit["net_operating_profit_paise"] == -23100

    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 4800
    assert client.get("/api/v1/reports/payables").json()["total_paise"] == 100000

    cash = client.get("/api/v1/reports/cash-flow").json()
    assert cash["cash_in_paise"] == 75000
    assert cash["cash_out_paise"] == 50000
    assert cash["upi_in_paise"] == 5000
    assert cash["upi_out_paise"] == 100000
    assert cash["cash_net_paise"] == 25000
    assert cash["upi_net_paise"] == -95000

    products = {row["name"]: row for row in client.get("/api/v1/products").json()["items"]}
    assert products["Sugar"]["current_stock"] == 18
    assert products["Tea"]["current_stock"] == 9
    assert products["Oil"]["current_stock"] == 25

    dashboard = client.get("/api/v1/dashboard").json()
    assert dashboard["today_sales_paise"] == 84800
    assert dashboard["today_cogs_paise"] == 57900
    assert dashboard["estimated_operating_profit_paise"] == -23100
    assert dashboard["customer_dues_paise"] == 4800
    assert dashboard["supplier_dues_paise"] == 100000
    assert dashboard["shop"]["name"] == "Anand Kirana Store"
