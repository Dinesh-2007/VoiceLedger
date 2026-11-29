"""Regression tests for all defects uncovered during the 100x-judge audit."""
from __future__ import annotations

from app.database import SessionLocal
from app.models import Shop


def test_tamil_credit_and_regional_voice_commands(client):
    tamil_credit = client.post(
        "/api/v1/voice/interpret",
        json={"text": "ரமேஷுக்கு 2 கிலோ சர்க்கரை கடனாக விற்றேன்."},
    ).json()
    assert tamil_credit["status"] == "draft", tamil_credit
    assert tamil_credit["intent"]["payment_method"] == "credit"
    assert tamil_credit["intent"]["customer_name"] == "Ramesh"
    assert tamil_credit["preview"]["outstanding_amount_paise"] == 8800

    for text in (
        "சர்க்கரை எவ்வளவு இருக்கு?",
        "चीनी कितना है?",
        "చక్కెర ఎంత ఉంది?",
    ):
        stock = client.post("/api/v1/voice/interpret", json={"text": text}).json()
        assert stock["status"] == "answer", (text, stock)
        assert stock["intent"]["intent"] == "CHECK_STOCK", (text, stock)
        assert "Sugar" in stock["answer"]["text"], (text, stock)

    hindi_expense = client.post(
        "/api/v1/voice/interpret",
        json={"text": "500 रुपये बिजली बिल नकद दिया।"},
    ).json()
    assert hindi_expense["status"] == "draft", hindi_expense
    assert hindi_expense["intent"]["intent"] == "CREATE_EXPENSE"
    assert hindi_expense["intent"]["category"] == "Electricity"
    assert hindi_expense["intent"]["amount_paise"] == 50000
    assert hindi_expense["intent"]["payment_method"] == "cash"

    tamil_purchase = client.post(
        "/api/v1/voice/interpret",
        json={"text": "குமார் டிரேடர்ஸிடமிருந்து 10 கிலோ சர்க்கரை 35 ரூபாய்க்கு வாங்கினேன்."},
    ).json()
    assert tamil_purchase["status"] == "draft", tamil_purchase
    assert tamil_purchase["intent"]["intent"] == "CREATE_PURCHASE"
    assert tamil_purchase["intent"]["supplier_name"] == "Kumar Traders"
    assert tamil_purchase["intent"]["items"][0]["unit_price_paise"] == 3500

    hindi_purchase = client.post(
        "/api/v1/voice/interpret",
        json={"text": "कुमार ट्रेडर्स से 10 किलो चीनी 35 रुपये में खरीदी।"},
    ).json()
    assert hindi_purchase["status"] == "draft", hindi_purchase
    assert hindi_purchase["intent"]["intent"] == "CREATE_PURCHASE"
    assert hindi_purchase["intent"]["supplier_name"] == "Kumar Traders"
    assert hindi_purchase["intent"]["customer_name"] is None
    assert hindi_purchase["intent"]["items"][0]["unit_price_paise"] == 3500


def test_unit_mismatch_clarification_explains_and_resolves(client):
    first = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Sold 250 ml oil for cash"},
    ).json()
    assert first["status"] == "clarification", first
    assert "packet" in first["clarification_question"]
    assert "ml" in first["clarification_question"]

    clarified = client.post(
        "/api/v1/voice/clarify",
        json={
            "intent": first["intent"],
            "answer": "1",
            "field": first["missing_fields"][0],
        },
    ).json()
    assert clarified["status"] == "draft", clarified
    assert clarified["preview"]["items"][0]["quantity"] == 1.0


def test_sales_report_excludes_credit_collections_from_sale_payment_split(client):
    sale_draft = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu."},
    ).json()["preview"]
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": sale_draft["draft_id"], "idempotency_key": "split-sale-1", "confirmed": True},
    )
    pay_draft = client.post(
        "/api/v1/voice/interpret",
        json={"text": "Ramesh paid 50 rupees through UPI."},
    ).json()["preview"]
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": pay_draft["draft_id"], "idempotency_key": "split-pay-1", "confirmed": True},
    )
    sales = client.get("/api/v1/reports/sales").json()
    assert sales["revenue_paise"] == 9800
    assert sales["cash_received_paise"] == 0
    assert sales["upi_received_paise"] == 0
    assert sales["credit_sales_paise"] == 9800


def test_inactive_party_with_balance_remains_in_receivables_and_payables(client):
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Inactive Debtor", "opening_balance_paise": 5000, "phone": "9876543210"},
    ).json()
    patched = client.patch(
        f"/api/v1/customers/{customer['id']}",
        json={"is_active": False, "phone": None},
    )
    assert patched.status_code == 200
    assert patched.json()["phone"] is None

    rec = client.get("/api/v1/reports/receivables").json()
    assert rec["total_paise"] == 5000
    assert any(row["id"] == customer["id"] for row in rec["with_balance"])

    supplier = client.post(
        "/api/v1/suppliers",
        json={"name": "Inactive Creditor", "opening_balance_paise": 7500},
    ).json()
    client.patch(f"/api/v1/suppliers/{supplier['id']}", json={"is_active": False})
    pay = client.get("/api/v1/reports/payables").json()
    assert pay["total_paise"] == 7500
    assert any(row["id"] == supplier["id"] for row in pay["with_balance"])


def test_csv_formula_injection_escaped_and_supplier_export_works(client, catalog):
    customer = client.post(
        "/api/v1/customers",
        json={"name": "=CMD|'/C calc'!A0", "opening_balance_paise": 1000},
    ).json()
    sale = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "SALE",
            "customer_id": customer["id"],
            "items": [{"product_id": catalog["products"]["Sugar"]["id"], "quantity": 1}],
            "payment_method": "credit",
        },
    ).json()
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": sale["draft_id"], "idempotency_key": "csv-inj-1", "confirmed": True},
    )
    txn_csv = client.get("/api/v1/export/transactions").text
    assert "'=CMD|'/C calc'!A0" in txn_csv

    client.post(
        "/api/v1/products",
        json={"name": "@SUM(1,2)", "selling_price_paise": 500},
    )
    inv_csv = client.get("/api/v1/export/inventory").text
    assert "'@SUM(1,2)" in inv_csv

    supplier = client.post(
        "/api/v1/suppliers",
        json={"name": "Safe Supplier", "opening_balance_paise": 2000},
    ).json()
    sup_csv = client.get(f"/api/v1/export/supplier-ledger/{supplier['id']}").text
    assert "Opening balance for Safe Supplier" in sup_csv
    sup_json = client.get(f"/api/v1/export/supplier-ledger/{supplier['id']}?format=json").json()
    assert sup_json["balance_inr"] == 20.0


def test_validation_rejects_whitespace_names_and_invalid_timezone(client):
    assert client.post("/api/v1/products", json={"name": "   ", "selling_price_paise": 1000}).status_code == 422
    assert client.post("/api/v1/customers", json={"name": "   "}).status_code == 422
    assert client.post("/api/v1/suppliers", json={"name": " \t "}).status_code == 422
    assert client.patch("/api/v1/shops/current", json={"name": "   "}).status_code == 422
    assert client.patch("/api/v1/shops/current", json={"timezone": "Invalid/Zone"}).status_code == 422
    health = client.get("/api/v1/health").json()
    assert health["shop_configured"] is True

    with SessionLocal() as db:
        db.query(Shop).delete()
        db.commit()
    assert client.get("/api/v1/health").json()["shop_configured"] is False


def test_purchase_reversal_restores_cost_and_rounding_is_half_up(client, catalog):
    oil = catalog["products"]["Oil"]
    old_cost = oil["cost_price_paise"]
    preview = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "PURCHASE",
            "items": [{"product_id": oil["id"], "quantity": 5, "unit_price_paise": 12300}],
            "supplier_id": catalog["suppliers"]["Kumar Traders"]["id"],
            "payment_method": "cash",
        },
    ).json()
    txn = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": "rev-cost-1", "confirmed": True},
    ).json()["transaction"]
    assert client.get(f"/api/v1/products/{oil['id']}").json()["cost_price_paise"] == 12300
    assert txn["movements"][0]["product_name"] == "Oil"

    rev_prev = client.post(f"/api/v1/transactions/{txn['id']}/reversal-preview", json={}).json()
    client.post(
        f"/api/v1/transactions/{txn['id']}/reverse",
        json={
            "confirmed": True,
            "expected_preview_hash": rev_prev["preview_hash"],
            "idempotency_key": "rev-cost-undo-1",
        },
    )
    assert client.get(f"/api/v1/products/{oil['id']}").json()["cost_price_paise"] == old_cost

    odd = client.post(
        "/api/v1/products",
        json={
            "name": "Half Up Dal",
            "unit": "kg",
            "cost_price_paise": 333,
            "selling_price_paise": 501,
            "opening_stock": 0.5,
        },
    ).json()
    assert odd["inventory_cost_value_paise"] == 167
