from __future__ import annotations

from app.database import SessionLocal
from app.services.seed import seed_demo
from conftest import detail_code


def test_health_and_capabilities_without_keys(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["ai_configured"] is False
    assert body["transcription_configured"] is False
    caps = client.get("/api/v1/capabilities").json()
    assert caps["manual_entry"] is True
    assert caps["voice_transcription"]["configured"] is False
    assert "GROQ_API_KEY" in caps["voice_transcription"]["message"]
    assert client.get("/api/health").json()["status"] == "ok"


def test_demo_seed_is_idempotent_and_matches_opening_stock(client):
    products = client.get("/api/v1/products").json()["items"]
    assert len(products) == 10
    by_name = {row["name"]: row for row in products}
    assert by_name["Sugar"]["current_stock"] == 20
    assert by_name["Sugar"]["cost_price_paise"] == 3600
    assert by_name["Sugar"]["selling_price_paise"] == 4400
    assert by_name["Tea"]["current_stock"] == 10
    assert by_name["Oil"]["current_stock"] == 10
    assert by_name["Soap"]["reorder_level"] == 10
    with SessionLocal() as db:
        seed_demo(db)
        seed_demo(db)
    products_again = client.get("/api/v1/products").json()["items"]
    assert len(products_again) == 10
    assert len(client.get("/api/v1/customers").json()["items"]) == 5
    assert len(client.get("/api/v1/suppliers").json()["items"]) == 3
    assert client.get("/api/v1/customers").json()["items"]
    ramesh = next(row for row in client.get("/api/v1/customers").json()["items"] if row["name"] == "Ramesh")
    assert ramesh["balance_paise"] == 0
    kumar = next(row for row in client.get("/api/v1/suppliers").json()["items"] if row["name"] == "Kumar Traders")
    assert kumar["balance_paise"] == 0


def test_product_create_update_and_stock_is_not_silently_overwritten(client):
    created = client.post(
        "/api/v1/products",
        json={
            "name": "Toor Dal Premium",
            "category": "Staples",
            "unit": "kg",
            "cost_price_paise": 9500,
            "selling_price_paise": 12000,
            "opening_stock": 12,
            "reorder_level": 4,
            "aliases": ["Thuvaram"],
        },
    )
    assert created.status_code == 201, created.text
    product = created.json()
    assert product["current_stock"] == 12
    assert product["inventory_cost_value_paise"] == 114000
    assert "Thuvaram" in product["aliases"]
    movements = client.get(f"/api/v1/products/{product['id']}/movements").json()["movements"]
    assert movements[0]["movement_type"] == "OPENING"
    duplicate = client.post(
        "/api/v1/products",
        json={"name": "toor dal premium", "unit": "kg", "selling_price_paise": 100},
    )
    assert duplicate.status_code == 409
    updated = client.patch(
        f"/api/v1/products/{product['id']}",
        json={"selling_price_paise": 13000, "current_stock": 999, "aliases": ["Toor"]},
    )
    assert updated.status_code == 200
    assert updated.json()["selling_price_paise"] == 13000
    assert updated.json()["current_stock"] == 12
    assert updated.json()["aliases"] == ["Toor"]
    low = client.get("/api/v1/products/low-stock").json()
    assert isinstance(low["items"], list)


def test_customer_and_supplier_opening_balances_create_ledger_entries(client):
    customer = client.post(
        "/api/v1/customers",
        json={"name": "Ganesh", "phone": "9876543210", "opening_balance_paise": 50000},
    )
    assert customer.status_code == 201
    customer = customer.json()
    assert customer["balance_paise"] == 50000
    ledger = client.get(f"/api/v1/customers/{customer['id']}/ledger").json()
    assert ledger["balance_paise"] == 50000
    assert ledger["entries"][0]["entry_type"] == "OPENING"
    duplicate = client.post("/api/v1/customers", json={"name": "ganesh"})
    assert duplicate.status_code == 409

    supplier = client.post(
        "/api/v1/suppliers",
        json={"name": "New Wholesale", "opening_balance_paise": 30000},
    )
    assert supplier.status_code == 201
    assert supplier.json()["balance_paise"] == 30000
    assert client.get("/api/v1/reports/payables").json()["total_paise"] == 30000
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 50000


def test_shop_profile_persists(client):
    updated = client.patch(
        "/api/v1/shops/current",
        json={"name": "Selvi Stores", "owner_name": "Selvi", "preferred_language": "ta"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Selvi Stores"
    assert updated.json()["preferred_language"] == "ta"
    assert client.get("/api/v1/dashboard").json()["shop"]["name"] == "Selvi Stores"
