from __future__ import annotations


def interpret(client, text: str):
    response = client.post("/api/v1/voice/interpret", json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


def test_voice_product_crud(client):
    created = interpret(client, "Add product Maggi at 14 rupees 20 packets")
    assert created["status"] == "answer"
    assert created["intent"]["intent"] == "CREATE_PRODUCT"
    assert created["answer"]["data"]["product"]["name"] == "Maggi"
    assert created["answer"]["data"]["product"]["selling_price_paise"] == 1400
    assert created["answer"]["data"]["product"]["current_stock"] == 20.0

    listed = interpret(client, "List all products")
    assert listed["status"] == "answer"
    assert any(p["name"] == "Maggi" for p in listed["answer"]["data"]["products"])

    updated = interpret(client, "Update Maggi price to 15 rupees")
    assert updated["status"] == "answer"
    assert updated["intent"]["intent"] == "UPDATE_PRODUCT"
    assert updated["answer"]["data"]["product"]["selling_price_paise"] == 1500

    deleted = interpret(client, "Delete product Maggi")
    assert deleted["status"] == "answer"
    assert deleted["intent"]["intent"] == "DELETE_PRODUCT"


def test_voice_customer_and_supplier_crud(client):
    cust = interpret(client, "Add customer Suresh phone 9876543210")
    assert cust["status"] == "answer"
    assert cust["intent"]["intent"] == "CREATE_CUSTOMER"
    assert cust["answer"]["data"]["name"] == "Suresh"

    listed_c = interpret(client, "List all customers")
    assert listed_c["status"] == "answer"
    assert any(c["name"] == "Suresh" for c in listed_c["answer"]["data"]["customers"])

    upd_c = interpret(client, "Update customer Suresh phone 9123456789")
    assert upd_c["status"] == "answer"
    assert upd_c["intent"]["intent"] == "UPDATE_CUSTOMER"

    del_c = interpret(client, "Delete customer Suresh")
    assert del_c["status"] == "answer"
    assert del_c["intent"]["intent"] == "DELETE_CUSTOMER"

    sup = interpret(client, "Add supplier Metro Wholesale")
    assert sup["status"] == "answer"
    assert sup["intent"]["intent"] == "CREATE_SUPPLIER"
    assert sup["answer"]["data"]["name"] == "Metro Wholesale"


def test_new_customer_can_be_added_mid_sale_without_charging_a_similar_customer(client):
    def customer_names():
        return {c["name"] for c in interpret(client, "List all customers")["answer"]["data"]["customers"]}

    def clarify(draft, answer):
        response = client.post("/api/v1/voice/clarify", json={
            "intent": draft["intent"], "field": draft["missing_fields"][0], "answer": answer,
        })
        assert response.status_code == 200, response.text
        return response.json()

    result = interpret(client, "Sold 2 kg sugar to Ramesh Kumar on credit")
    assert result["status"] == "clarification"
    assert result["new_customer_name"] == "Ramesh Kumar"
    assert "Say “Yes” to add Ramesh Kumar" in result["clarification_question"]
    assert "separate confirmation" not in result["clarification_question"]
    assert "Ramesh Kumar" not in customer_names()
    result = clarify(result, "Ramesh Kumar")
    assert result["status"] == "clarification"
    assert "Ramesh Kumar" not in customer_names()

    result = clarify(result, "Add customer Ramesh Kumar")
    assert result["status"] == "draft"
    assert result["resolved"]["customer_name"] == "Ramesh Kumar"
    assert result["resolved"]["items"][0]["quantity"] == 2
    assert "Ramesh Kumar" in customer_names()
    assert not interpret(client, "Show recent transactions")["answer"]["data"]["transactions"]
    confirmed = client.post("/api/v1/transactions/confirm", json={
        "draft_id": result["preview"]["draft_id"],
        "idempotency_key": "new-customer-sale",
        "confirmed": True,
        "expected_preview_hash": result["preview"]["preview_hash"],
    })
    assert confirmed.status_code == 200, confirmed.text
    existing_sale = interpret(client, "Sold 1 kg sugar to Ramesh on credit")
    assert existing_sale["resolved"]["customer_name"] == "Ramesh"


def test_voice_new_customer_supports_tamil_and_tanglish(client):
    result = interpret(client, "Rendu kilo sakkarai Priya ku kadan kodu")
    assert result["status"] == "clarification"
    assert result["new_customer_name"] == "Priya"
    tamil_sale = interpret(client, "2 கிலோ சர்க்கரை பிரியாவுக்கு கடன் கொடு")
    assert tamil_sale["status"] == "clarification"
    assert tamil_sale["new_customer_name"] == "பிரியா"
    tamil = interpret(client, "புதிய வாடிக்கையாளர் பிரியா சேர்க்கவும்")
    assert tamil["status"] == "answer"
    assert tamil["answer"]["data"]["name"] == "பிரியா"


def test_voice_daily_closing_recent_and_reversal(client):
    sale = interpret(client, "Sold 2 kg sugar cash")
    assert sale["status"] == "draft"
    confirm = client.post(
        "/api/v1/transactions/confirm",
        json={
            "draft_id": sale["preview"]["draft_id"],
            "idempotency_key": "voice-crud-sale-1",
            "confirmed": True,
            "expected_preview_hash": sale["preview"]["preview_hash"],
        },
    )
    assert confirm.status_code == 200, confirm.text

    recent = interpret(client, "Show recent transactions")
    assert recent["status"] == "answer"
    assert len(recent["answer"]["data"]["transactions"]) >= 1

    closing = interpret(client, "Daily closing summary")
    assert closing["status"] == "answer"
    assert closing["intent"]["intent"] == "GET_DAILY_CLOSING"
    assert closing["answer"]["data"]["net_cash_paise"] >= 8800

    rev = interpret(client, "Undo last transaction")
    assert rev["status"] == "reversal_draft"
    assert rev["reversal_preview"]["transaction_id"]


def test_voice_navigation_and_assistant_controls(client):
    reports = interpret(client, "Open reports")
    assert reports["status"] == "answer"
    assert reports["intent"]["intent"] == "OPEN_SCREEN"
    assert reports["navigate"] == "Reports"
    assert reports["spoken_reply"] == "Opening Reports."

    khata = interpret(client, "Take me to khata")
    assert khata["navigate"] == "Khata"

    inventory = interpret(client, "Go to inventory")
    assert inventory["navigate"] == "Inventory"

    wake = interpret(client, "Start listening")
    assert wake["intent"]["intent"] == "START_LISTENING"
    assert wake["action"] == "start_listening"
    assert wake["spoken_reply"]

    sleep = interpret(client, "Stop listening")
    assert sleep["intent"]["intent"] == "STOP_LISTENING"
    assert sleep["action"] == "stop_listening"


def test_spoken_reply_present_for_every_result(client):
    answer = interpret(client, "How much sugar is in stock?")
    assert answer["status"] == "answer"
    assert answer["spoken_reply"]

    draft = interpret(client, "Sold 2 kg sugar cash")
    assert draft["status"] == "draft"
    assert draft["spoken_reply"]

    missing = interpret(client, "Sold sugar")
    assert missing["status"] == "clarification"
    assert missing["spoken_reply"]


def test_tanglish_and_tamil_commands_are_understood(client):
    """Whisper writes Tamil speech in Roman letters, so the local parser must
    understand the transliterated command words too."""
    stock = interpret(client, "Sarkarai stock evlo irukku")
    assert stock["status"] == "answer", stock
    assert stock["intent"]["intent"] == "CHECK_STOCK"
    assert stock["answer"]["data"]["products"][0]["name"] == "Sugar"
    assert "இருப்பு" in stock["spoken_reply"]

    tamil_stock = interpret(client, "சர்க்கரை எவ்வளவு இருக்கு")
    assert tamil_stock["status"] == "answer"
    assert tamil_stock["intent"]["intent"] == "CHECK_STOCK"

    sale = interpret(client, "Rendu kilo sakkarai Ramesh ku kadan kodu")
    assert sale["status"] == "draft"
    assert sale["intent"]["intent"] == "CREATE_SALE"
    assert sale["intent"]["items"][0]["quantity"] == 2

    # An English "undo" must not be read as the Tamil word "undo" (is there).
    rev = interpret(client, "Undo last transaction")
    assert rev["intent"]["intent"] == "REVERSE_TRANSACTION"


def test_tanglish_never_returns_an_empty_spoken_reply(client):
    for text in (
        "Sarkarai evlo irukku",
        "Sugar stock evlo irukku",
        "Reports open pannu",
        "Podhum",
    ):
        result = interpret(client, text)
        assert result["spoken_reply"], text


def test_stock_reply_follows_each_command_without_a_language_preference(client):
    for text, language, reply_word in (
        ("Sarkarai stock evlo irukku", "ta", "இருப்பு"),
        ("How much sugar is in stock?", "en", "available"),
        ("Sugar kitna bacha hai", "hi", "उपलब्ध"),
        ("Sugar entha undi", "te", "అందుబాటులో"),
        ("சர்க்கரை எவ்வளவு இருக்கு", "ta", "இருப்பு"),
    ):
        response = client.post("/api/v1/voice/interpret", json={"text": text})
        assert response.status_code == 200
        result = response.json()
        assert result["status"] == "answer", result
        assert result["language"] == language
        assert result["answer"]["data"]["products"][0]["name"] == "Sugar"
        assert reply_word in result["spoken_reply"]
