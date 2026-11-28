from __future__ import annotations


def test_sync_push_requires_confirmation_then_commits_once(client, catalog):
    sugar = catalog["products"]["Sugar"]
    payload = {
        "transaction_type": "SALE",
        "items": [{"product_id": sugar["id"], "quantity": 1}],
        "payment_method": "cash",
    }
    preview = client.post("/api/v1/transactions/preview", json=payload).json()
    unconfirmed = client.post(
        "/api/v1/sync/push",
        json={
            "operations": [
                {
                    "client_operation_id": "offline-op-1",
                    "operation_type": "SALE",
                    "payload": payload,
                    "preview_hash": preview["preview_hash"],
                    "confirmed": False,
                }
            ]
        },
    )
    assert unconfirmed.status_code == 200
    result = unconfirmed.json()["results"][0]
    assert result["status"] == "NEEDS_CONFIRMATION"
    assert client.get(f"/api/v1/products/{sugar['id']}").json()["current_stock"] == 20

    confirmed = client.post(
        "/api/v1/sync/push",
        json={
            "operations": [
                {
                    "client_operation_id": "offline-op-1",
                    "operation_type": "SALE",
                    "payload": payload,
                    "preview_hash": preview["preview_hash"],
                    "confirmed": True,
                }
            ]
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["results"][0]["status"] == "SYNCED"
    assert client.get(f"/api/v1/products/{sugar['id']}").json()["current_stock"] == 19

    replay = client.post(
        "/api/v1/sync/push",
        json={
            "operations": [
                {
                    "client_operation_id": "offline-op-1",
                    "operation_type": "SALE",
                    "payload": payload,
                    "preview_hash": preview["preview_hash"],
                    "confirmed": True,
                }
            ]
        },
    )
    assert replay.json()["results"][0]["duplicate"] is True
    assert client.get(f"/api/v1/products/{sugar['id']}").json()["current_stock"] == 19
    assert client.get("/api/v1/sync/status").json()["records"][0]["status"] == "SYNCED"


def test_sync_push_with_stale_hash_returns_fresh_preview(client, catalog):
    sugar = catalog["products"]["Sugar"]
    payload = {
        "transaction_type": "SALE",
        "items": [{"product_id": sugar["id"], "quantity": 1}],
        "payment_method": "cash",
    }
    response = client.post(
        "/api/v1/sync/push",
        json={
            "operations": [
                {
                    "client_operation_id": "offline-op-stale",
                    "operation_type": "SALE",
                    "payload": payload,
                    "preview_hash": "stale-hash",
                    "confirmed": True,
                }
            ]
        },
    )
    result = response.json()["results"][0]
    assert result["status"] == "NEEDS_CONFIRMATION"
    assert result["preview"]["preview_hash"] != "stale-hash"
    assert client.get(f"/api/v1/products/{sugar['id']}").json()["current_stock"] == 20


def test_exports_return_csv_and_json(client, catalog):
    csv_response = client.get("/api/v1/export/inventory")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "Sugar" in csv_response.text
    assert "selling_price_inr" in csv_response.text
    json_response = client.get("/api/v1/export/inventory?format=json").json()
    assert json_response["count"] == 10
    ramesh = catalog["customers"]["Ramesh"]
    ledger = client.get(f"/api/v1/export/customer-ledger/{ramesh['id']}?format=json").json()
    assert ledger["customer"]["name"] == "Ramesh"
    assert ledger["balance_inr"] == 0


def test_sync_cannot_commit_without_preview_or_mutate_queued_payload(client, catalog):
    sugar = catalog["products"]["Sugar"]
    op = {"client_operation_id": "offline-guard", "operation_type": "SALE", "confirmed": True,
          "payload": {"transaction_type": "SALE", "items": [{"product_id": sugar["id"], "quantity": 1}]}}
    result = client.post("/api/v1/sync/push", json={"operations": [op]}).json()["results"][0]
    assert result["status"] == "NEEDS_CONFIRMATION"
    op["preview_hash"] = result["preview"]["preview_hash"]
    op["payload"]["items"][0]["quantity"] = 2
    conflict = client.post("/api/v1/sync/push", json={"operations": [op]}).json()["results"][0]
    assert conflict["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert client.get("/api/v1/transactions").json()["total"] == 0
