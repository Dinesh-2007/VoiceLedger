from __future__ import annotations

from conftest import detail_code


def sale_payload(catalog, items, payment="cash", customer=None, payments=None, discount=0):
    payload = {
        "transaction_type": "SALE",
        "items": [{"product_id": catalog["products"][name]["id"], "quantity": qty} for name, qty in items],
        "payment_method": payment,
        "discount_paise": discount,
    }
    if customer:
        payload["customer_id"] = catalog["customers"][customer]["id"]
    if payments:
        payload["payments"] = [{"method": method, "amount_paise": amount} for method, amount in payments]
    return payload


def purchase_payload(catalog, items, payment="cash", supplier=None, payments=None, prices=None, amount_paid_paise=None):
    payload = {
        "transaction_type": "PURCHASE",
        "items": [
            {
                "product_id": catalog["products"][name]["id"],
                "quantity": qty,
                **({"unit_price_paise": prices[name]} if prices and name in prices else {}),
            }
            for name, qty in items
        ],
        "payment_method": payment,
    }
    if supplier:
        payload["supplier_id"] = catalog["suppliers"][supplier]["id"]
    if payments:
        payload["payments"] = [{"method": method, "amount_paise": amount} for method, amount in payments]
    if amount_paid_paise is not None:
        payload["amount_paid_paise"] = amount_paid_paise
    return payload


def confirm(client, payload, key):
    preview = client.post("/api/v1/transactions/preview", json=payload)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    response = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": body["draft_id"], "idempotency_key": key, "confirmed": True},
    )
    return body, response


def test_cash_sale_updates_stock_cash_and_cogs(client, catalog):
    payload = sale_payload(catalog, [("Sugar", 2)], payment="cash")
    preview, response = confirm(client, payload, "cash-sale-key-1")
    assert preview["total_paise"] == 8800
    assert preview["paid_amount_paise"] == 8800
    assert preview["outstanding_amount_paise"] == 0
    assert preview["stock_changes"][0]["after"] == 18
    assert preview["items"][0]["cost_of_goods_sold_paise"] == 7200
    assert response.status_code == 200, response.text
    assert response.json()["transaction"]["transaction_type"] == "SALE"
    product = client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()
    assert product["current_stock"] == 18
    sales = client.get("/api/v1/reports/sales").json()
    assert sales["revenue_paise"] == 8800
    assert sales["cogs_paise"] == 7200
    assert sales["gross_profit_paise"] == 1600
    assert sales["cash_received_paise"] == 8800
    assert sales["upi_received_paise"] == 0
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 0


def test_upi_sale_is_recorded_as_reported_not_verified(client, catalog):
    _, response = confirm(client, sale_payload(catalog, [("Tea", 1)], payment="upi"), "upi-sale-key-1")
    assert response.status_code == 200
    payment = response.json()["transaction"]["payments"][0]
    assert payment["method"] == "upi"
    assert payment["direction"] == "IN"
    assert payment["payment_status"] == "RECORDED"
    cash = client.get("/api/v1/reports/cash-flow").json()
    assert cash["upi_in_paise"] == 1000
    assert cash["cash_in_paise"] == 0


def test_multi_item_credit_sale_updates_ramesh_and_cogs(client, catalog):
    payload = sale_payload(catalog, [("Sugar", 2), ("Tea", 1)], payment="credit", customer="Ramesh")
    preview, response = confirm(client, payload, "credit-sale-key-1")
    assert preview["total_paise"] == 9800
    assert preview["outstanding_amount_paise"] == 9800
    assert response.status_code == 200
    assert response.json()["transaction"]["total_paise"] == 9800
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 18
    assert client.get(f"/api/v1/products/{catalog['products']['Tea']['id']}").json()["current_stock"] == 9
    ramesh = client.get(f"/api/v1/customers/{catalog['customers']['Ramesh']['id']}").json()
    assert ramesh["balance_paise"] == 9800
    assert ramesh["ledger"][-1]["entry_type"] == "CREDIT_SALE"
    sales = client.get("/api/v1/reports/sales").json()
    assert sales["revenue_paise"] == 9800
    assert sales["cogs_paise"] == 7900
    assert sales["gross_profit_paise"] == 1900
    assert sales["cash_received_paise"] == 0
    assert sales["credit_sales_paise"] == 9800


def test_partial_and_mixed_payment_sale(client, catalog):
    payload = sale_payload(
        catalog,
        [("Oil", 2)],
        payment="mixed",
        customer="Ramesh",
        payments=[("cash", 10000), ("upi", 10000)],
    )
    preview, response = confirm(client, payload, "mixed-sale-key-1")
    assert preview["total_paise"] == 30000
    assert preview["paid_amount_paise"] == 20000
    assert preview["outstanding_amount_paise"] == 10000
    assert response.status_code == 200
    assert client.get(f"/api/v1/customers/{catalog['customers']['Ramesh']['id']}").json()["balance_paise"] == 10000
    cash = client.get("/api/v1/reports/cash-flow").json()
    assert cash["cash_in_paise"] == 10000
    assert cash["upi_in_paise"] == 10000


def test_mixed_payment_must_sum_within_total(client, catalog):
    payload = sale_payload(
        catalog,
        [("Oil", 1)],
        payment="mixed",
        customer="Ramesh",
        payments=[("cash", 10000), ("upi", 10000)],
    )
    response = client.post("/api/v1/transactions/preview", json=payload)
    assert response.status_code == 422
    assert detail_code(response) == "OVERPAYMENT"


def test_credit_sale_requires_customer(client, catalog):
    response = client.post("/api/v1/transactions/preview", json=sale_payload(catalog, [("Sugar", 1)], payment="credit"))
    assert response.status_code == 422
    assert detail_code(response) == "CUSTOMER_REQUIRED"


def test_purchase_paid_and_unpaid_updates_stock_and_supplier(client, catalog):
    payload = purchase_payload(
        catalog,
        [("Oil", 20)],
        payment="upi",
        supplier="Kumar Traders",
        prices={"Oil": 10000},
        amount_paid_paise=100000,
    )
    preview, response = confirm(client, payload, "purchase-paid-key-1")
    assert preview["total_paise"] == 200000
    assert preview["outstanding_amount_paise"] == 100000
    assert response.status_code == 200
    oil = client.get(f"/api/v1/products/{catalog['products']['Oil']['id']}").json()
    assert oil["current_stock"] == 30
    assert oil["inventory_cost_value_paise"] == 300000
    assert oil["average_cost_paise"] == 10000
    kumar = client.get(f"/api/v1/suppliers/{catalog['suppliers']['Kumar Traders']['id']}").json()
    assert kumar["balance_paise"] == 100000
    profit = client.get("/api/v1/reports/profit").json()
    assert profit["operating_expenses_paise"] == 0
    assert profit["cogs_paise"] == 0
    assert client.get("/api/v1/reports/cash-flow").json()["upi_out_paise"] == 100000

    unpaid = purchase_payload(catalog, [("Rice", 10)], payment="unpaid", supplier="Kumar Traders")
    preview, response = confirm(client, unpaid, "purchase-unpaid-key-1")
    assert preview["total_paise"] == 45000
    assert preview["outstanding_amount_paise"] == 45000
    assert response.status_code == 200
    assert client.get(f"/api/v1/products/{catalog['products']['Rice']['id']}").json()["current_stock"] == 60
    assert client.get(f"/api/v1/suppliers/{catalog['suppliers']['Kumar Traders']['id']}").json()["balance_paise"] == 145000


def test_unpaid_purchase_requires_supplier(client, catalog):
    response = client.post(
        "/api/v1/transactions/preview",
        json=purchase_payload(catalog, [("Rice", 1)], payment="unpaid"),
    )
    assert response.status_code == 422
    assert detail_code(response) == "SUPPLIER_REQUIRED"


def test_customer_collection_reduces_balance_without_new_sales(client, catalog):
    confirm(client, sale_payload(catalog, [("Sugar", 2), ("Tea", 1)], payment="credit", customer="Ramesh"), "collection-sale-key")
    payload = {
        "transaction_type": "CUSTOMER_PAYMENT",
        "customer_id": catalog["customers"]["Ramesh"]["id"],
        "amount_paise": 5000,
        "payment_method": "upi",
    }
    preview, response = confirm(client, payload, "customer-payment-key-1")
    assert preview["account_changes"][0]["before_paise"] == 9800
    assert preview["account_changes"][0]["after_paise"] == 4800
    assert response.status_code == 200
    assert client.get(f"/api/v1/customers/{catalog['customers']['Ramesh']['id']}").json()["balance_paise"] == 4800
    sales = client.get("/api/v1/reports/sales").json()
    assert sales["revenue_paise"] == 9800
    assert sales["sales_count"] == 1
    cash = client.get("/api/v1/reports/cash-flow").json()
    assert cash["upi_in_paise"] == 5000
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 18


def test_customer_payment_cannot_exceed_balance(client, catalog):
    confirm(client, sale_payload(catalog, [("Sugar", 1)], payment="credit", customer="Ramesh"), "overpay-sale-key")
    response = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "CUSTOMER_PAYMENT",
            "customer_id": catalog["customers"]["Ramesh"]["id"],
            "amount_paise": 5000,
            "payment_method": "cash",
        },
    )
    assert response.status_code == 422
    assert detail_code(response) == "OVERPAYMENT"


def test_supplier_payment_reduces_payable_and_cash(client, catalog):
    confirm(
        client,
        purchase_payload(catalog, [("Oil", 20)], payment="unpaid", supplier="Kumar Traders", prices={"Oil": 10000}),
        "supplier-payment-purchase",
    )
    payload = {
        "transaction_type": "SUPPLIER_PAYMENT",
        "supplier_id": catalog["suppliers"]["Kumar Traders"]["id"],
        "amount_paise": 50000,
        "payment_method": "cash",
    }
    preview, response = confirm(client, payload, "supplier-payment-key-1")
    assert preview["account_changes"][0]["before_paise"] == 200000
    assert preview["account_changes"][0]["after_paise"] == 150000
    assert response.status_code == 200
    assert client.get(f"/api/v1/suppliers/{catalog['suppliers']['Kumar Traders']['id']}").json()["balance_paise"] == 150000
    cash = client.get("/api/v1/reports/cash-flow").json()
    assert cash["cash_out_paise"] == 50000
    assert client.get("/api/v1/reports/profit").json()["operating_expenses_paise"] == 0


def test_expense_reduces_net_profit_not_inventory(client, catalog):
    payload = {
        "transaction_type": "EXPENSE",
        "category": "Electricity",
        "description": "Electricity bill",
        "amount_paise": 50000,
        "payment_method": "cash",
    }
    preview, response = confirm(client, payload, "expense-key-1")
    assert preview["total_paise"] == 50000
    assert response.status_code == 200
    profit = client.get("/api/v1/reports/profit").json()
    assert profit["operating_expenses_paise"] == 50000
    assert profit["net_operating_profit_paise"] == -50000
    assert client.get("/api/v1/reports/cash-flow").json()["cash_out_paise"] == 50000
    oil = client.get(f"/api/v1/products/{catalog['products']['Oil']['id']}").json()
    assert oil["current_stock"] == 10
    expenses = client.get("/api/v1/expenses").json()
    assert expenses["total_paise"] == 50000
    assert expenses["by_category"][0]["category"] == "Electricity"


def test_stock_adjustment_requires_reason_and_preserves_history(client, catalog):
    biscuits = catalog["products"]["Biscuits"]
    bad = client.post(
        "/api/v1/transactions/preview",
        json={"transaction_type": "STOCK_ADJUSTMENT", "product_id": biscuits["id"], "adjustment_quantity": -2},
    )
    assert bad.status_code == 422
    assert detail_code(bad) == "REASON_REQUIRED"
    payload = {
        "transaction_type": "STOCK_ADJUSTMENT",
        "product_id": biscuits["id"],
        "adjustment_quantity": -2,
        "reason": "Damaged packets",
    }
    preview, response = confirm(client, payload, "adjustment-key-1")
    assert preview["stock_changes"][0]["after"] == 23
    assert response.status_code == 200
    product = client.get(f"/api/v1/products/{biscuits['id']}").json()
    assert product["current_stock"] == 23
    assert product["inventory_cost_value_paise"] == 18400
    movement = product["movements"][0]
    assert movement["movement_type"] == "ADJUSTMENT"
    assert movement["reason"] == "Damaged packets"
    reverse = client.post(
        f"/api/v1/transactions/{response.json()['transaction']['id']}/reverse",
        json={"idempotency_key": "adjustment-reverse-key", "confirmed": True, "expected_preview_hash": "not-reversible"},
    )
    assert reverse.status_code == 409


def test_insufficient_stock_and_invalid_quantity_rejected(client, catalog):
    too_much = client.post("/api/v1/transactions/preview", json=sale_payload(catalog, [("Sugar", 1000)]))
    assert too_much.status_code == 409
    assert detail_code(too_much) == "INSUFFICIENT_STOCK"
    zero = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "SALE",
            "items": [{"product_id": catalog["products"]["Sugar"]["id"], "quantity": 0}],
            "payment_method": "cash",
        },
    )
    assert zero.status_code == 422
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 20


def test_discount_cannot_exceed_subtotal(client, catalog):
    response = client.post("/api/v1/transactions/preview", json=sale_payload(catalog, [("Sugar", 1)], discount=5000))
    assert response.status_code == 422
    assert detail_code(response) == "DISCOUNT_TOO_LARGE"


def test_confirmation_is_required(client, catalog):
    preview = client.post("/api/v1/transactions/preview", json=sale_payload(catalog, [("Sugar", 1)])).json()
    response = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": "no-confirm-key", "confirmed": False},
    )
    assert response.status_code == 422
    assert detail_code(response) == "CONFIRMATION_REQUIRED"
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 20


def test_idempotent_confirmation_returns_original_and_rejects_key_reuse(client, catalog):
    payload = sale_payload(catalog, [("Sugar", 1)])
    preview = client.post("/api/v1/transactions/preview", json=payload).json()
    body = {"draft_id": preview["draft_id"], "idempotency_key": "repeat-confirm-key", "confirmed": True}
    first = client.post("/api/v1/transactions/confirm", json=body)
    assert first.status_code == 200
    second = client.post("/api/v1/transactions/confirm", json=body)
    assert second.status_code == 200
    assert second.json()["replayed"] is True
    assert second.json()["transaction"]["public_id"] == first.json()["transaction"]["public_id"]
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 19

    other_payload = sale_payload(catalog, [("Tea", 1)])
    other_preview = client.post("/api/v1/transactions/preview", json=other_payload).json()
    conflict = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": other_preview["draft_id"], "idempotency_key": "repeat-confirm-key", "confirmed": True},
    )
    assert conflict.status_code == 409
    assert detail_code(conflict) == "IDEMPOTENCY_CONFLICT"


def test_stale_preview_is_rejected_without_extra_writes(client, catalog):
    payload = sale_payload(catalog, [("Sugar", 2)])
    preview = client.post("/api/v1/transactions/preview", json=payload).json()
    other, other_response = confirm(client, sale_payload(catalog, [("Sugar", 3)]), "stale-other-key")
    assert other_response.status_code == 200
    stock_after_other = client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"]
    stale = client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": "stale-confirm-key", "confirmed": True},
    )
    assert stale.status_code == 409
    assert detail_code(stale) == "STALE_PREVIEW"
    assert stale.json()["detail"]["preview"]["total_paise"] == 8800
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == stock_after_other
    refreshed = stale.json()["detail"]["preview"]
    retry = client.post("/api/v1/transactions/confirm", json={
        "draft_id": refreshed["draft_id"], "expected_preview_hash": refreshed["preview_hash"],
        "idempotency_key": "stale-confirm-key", "confirmed": True,
    })
    assert retry.status_code == 200, retry.text


def test_failure_after_stock_and_ledger_flush_rolls_back(client, catalog, monkeypatch):
    payload = sale_payload(catalog, [("Sugar", 2)], payment="credit", customer="Ramesh")
    preview = client.post("/api/v1/transactions/preview", json=payload).json()
    def fail_after_writes(db, *args):
        db.flush()
        raise RuntimeError("Simulated failure before commit")
    monkeypatch.setattr("app.services.transaction_engine.audit", fail_after_writes)
    response = client.post("/api/v1/transactions/confirm", json={
        "draft_id": preview["draft_id"], "idempotency_key": "injected-rollback-test", "confirmed": True,
    })
    assert response.status_code == 500
    assert client.get("/api/v1/transactions").json()["total"] == 0
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 20
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 0


def test_weighted_average_cost_and_historical_cogs_are_preserved(client, catalog):
    confirm(
        client,
        purchase_payload(catalog, [("Oil", 10)], payment="cash", supplier="Kumar Traders", prices={"Oil": 12000}),
        "average-purchase-key",
    )
    oil = client.get(f"/api/v1/products/{catalog['products']['Oil']['id']}").json()
    assert oil["current_stock"] == 20
    assert oil["inventory_cost_value_paise"] == 220000
    assert oil["average_cost_paise"] == 11000
    confirm(client, sale_payload(catalog, [("Oil", 5)], payment="cash"), "average-sale-key")
    sales = client.get("/api/v1/reports/sales").json()
    assert sales["cogs_paise"] == 55000
    assert sales["gross_profit_paise"] == 20000
    client.patch(f"/api/v1/products/{catalog['products']['Oil']['id']}", json={"cost_price_paise": 99900})
    sales_after = client.get("/api/v1/reports/sales").json()
    assert sales_after["cogs_paise"] == 55000
    detail = client.get("/api/v1/transactions").json()["items"][0]
    full = client.get(f"/api/v1/transactions/{detail['id']}").json()
    assert full["items"][0]["unit_cost_paise"] == 11000


def test_sale_reversal_restores_stock_and_ledger(client, catalog):
    payload = sale_payload(catalog, [("Sugar", 2), ("Tea", 1)], payment="credit", customer="Ramesh")
    _, response = confirm(client, payload, "reverse-sale-key")
    txn = response.json()["transaction"]
    preview = client.post(f"/api/v1/transactions/{txn['id']}/reversal-preview")
    assert preview.status_code == 200
    assert preview.json()["stock_changes"][0]["after"] == 20
    reversed_response = client.post(
        f"/api/v1/transactions/{txn['id']}/reverse",
        json={"idempotency_key": "reverse-sale-key-2", "reason": "Wrong entry", "confirmed": True, "expected_preview_hash": preview.json()["preview_hash"]},
    )
    assert reversed_response.status_code == 200, reversed_response.text
    assert reversed_response.json()["transaction"]["transaction_type"] == "REVERSAL"
    assert client.get(f"/api/v1/products/{catalog['products']['Sugar']['id']}").json()["current_stock"] == 20
    assert client.get(f"/api/v1/products/{catalog['products']['Tea']['id']}").json()["current_stock"] == 10
    assert client.get(f"/api/v1/customers/{catalog['customers']['Ramesh']['id']}").json()["balance_paise"] == 0
    assert client.get("/api/v1/reports/sales").json()["revenue_paise"] == 0
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 0
    detail = client.get(f"/api/v1/transactions/{txn['id']}").json()
    assert detail["status"] == "REVERSED"
    assert detail["reversal_transaction"]["transaction_type"] == "REVERSAL"
    again = client.post(
        f"/api/v1/transactions/{txn['id']}/reverse",
        json={"idempotency_key": "reverse-sale-key-3", "confirmed": True, "expected_preview_hash": preview.json()["preview_hash"]},
    )
    assert again.status_code == 409


def test_purchase_reversal_rejected_when_stock_already_sold(client, catalog):
    _, response = confirm(
        client,
        purchase_payload(catalog, [("Oil", 20)], payment="unpaid", supplier="Kumar Traders", prices={"Oil": 10000}),
        "reverse-purchase-key",
    )
    purchase_id = response.json()["transaction"]["id"]
    confirm(client, sale_payload(catalog, [("Oil", 25)], payment="cash"), "reverse-purchase-sale-key")
    preview = client.post(f"/api/v1/transactions/{purchase_id}/reversal-preview").json()
    reverse = client.post(
        f"/api/v1/transactions/{purchase_id}/reverse",
        json={"idempotency_key": "reverse-purchase-key-2", "confirmed": True, "expected_preview_hash": preview["preview_hash"]},
    )
    assert reverse.status_code == 409
    assert detail_code(reverse) == "INSUFFICIENT_STOCK"


def test_reverse_collected_credit_cannot_make_negative_balance(client, catalog):
    _, result = confirm(client, sale_payload(catalog, [("Sugar",1)], payment="credit", customer="Ramesh"), "collected-credit-sale")
    txn_id = result.json()["transaction"]["id"]
    confirm(client, {"transaction_type":"CUSTOMER_PAYMENT", "customer_id":catalog["customers"]["Ramesh"]["id"],
                     "amount_paise":1000}, "credit-collection-payment")
    preview = client.post(f"/api/v1/transactions/{txn_id}/reversal-preview").json()
    response = client.post(f"/api/v1/transactions/{txn_id}/reverse",json={
        "idempotency_key":"collected-credit-reverse", "confirmed":True, "expected_preview_hash":preview["preview_hash"],
    })
    assert detail_code(response) == "NEGATIVE_BALANCE"
    assert client.get("/api/v1/reports/receivables").json()["total_paise"] == 3400


def test_transaction_history_filters_and_detail(client, catalog):
    confirm(client, sale_payload(catalog, [("Sugar", 1)], payment="cash"), "history-sale-key")
    confirm(
        client,
        purchase_payload(catalog, [("Rice", 2)], payment="unpaid", supplier="Kumar Traders"),
        "history-purchase-key",
    )
    all_rows = client.get("/api/v1/transactions").json()
    assert all_rows["total"] == 2
    sales = client.get("/api/v1/transactions?transaction_type=SALE").json()
    assert sales["total"] == 1
    search = client.get("/api/v1/transactions?search=Kumar").json()
    assert search["total"] == 1
    detail = client.get(f"/api/v1/transactions/{all_rows['items'][0]['id']}").json()
    assert "items" in detail and "payments" in detail and "movements" in detail
