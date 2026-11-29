from __future__ import annotations

import httpx
import pytest

from conftest import detail_code


def interpret(client, text):
    response = client.post("/api/v1/voice/interpret", json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


def test_local_parser_handles_english_tanglish_hinglish_and_scripts(client):
    tanglish = interpret(client, "Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu.")
    assert tanglish["status"] == "draft"
    assert tanglish["intent"]["intent"] == "CREATE_SALE"
    assert tanglish["intent"]["customer_name"] == "Ramesh"
    assert tanglish["intent"]["payment_method"] == "credit"
    assert [(item["product_name"], item["quantity"]) for item in tanglish["intent"]["items"]] == [("Sugar", 2.0), ("Tea", 1.0)]
    assert tanglish["preview"]["total_paise"] == 9800
    assert tanglish["preview"]["outstanding_amount_paise"] == 9800
    assert tanglish["provider"] == "local"

    english = interpret(client, "Sold 5 oil packets for 150 each, cash.")
    assert english["status"] == "draft"
    assert english["intent"]["items"][0]["quantity"] == 5
    assert english["intent"]["items"][0]["unit_price_paise"] == 15000
    assert english["preview"]["total_paise"] == 75000

    hinglish = interpret(client, "Ramesh ko do kilo sugar udhaar mein diya.")
    assert hinglish["status"] == "draft"
    assert hinglish["intent"]["customer_name"] == "Ramesh"
    assert hinglish["intent"]["payment_method"] == "credit"

    tamil = interpret(client, "ரமேஷுக்கு இரண்டு கிலோ சர்க்கரை கடனாக விற்றேன்.")
    assert tamil["status"] == "draft"
    assert tamil["intent"]["customer_name"] == "Ramesh"
    assert tamil["intent"]["items"][0]["quantity"] == 2

    hindi = interpret(client, "रमेश को दो किलो चीनी उधार दी।")
    assert hindi["status"] == "draft"
    assert hindi["intent"]["customer_name"] == "Ramesh"
    assert hindi["intent"]["items"][0]["quantity"] == 2

    telugu = interpret(client, "రమేష్‌కు రెండు కిలోల చక్కెర అప్పుగా అమ్మాను.")
    assert telugu["status"] == "draft", telugu
    assert telugu["intent"]["customer_name"] == "Ramesh"
    assert telugu["intent"]["items"][0]["quantity"] == 2


def test_voice_queries_answer_from_database(client):
    stock = interpret(client, "How much sugar is available?")
    assert stock["status"] == "answer"
    assert "20 kg" in stock["answer"]["text"]
    low = interpret(client, "Show low-stock products.")
    assert low["status"] == "answer"
    assert "Soap" in low["answer"]["text"]
    balance = interpret(client, "How much does Ramesh owe?")
    assert balance["status"] == "answer"
    assert "no outstanding" in balance["answer"]["text"].lower()
    sales = interpret(client, "What were today's sales?")
    assert sales["status"] == "answer"
    assert "0 sale" in sales["answer"]["text"]
    help_answer = interpret(client, "help")
    assert help_answer["status"] == "answer"
    assert help_answer["answer"]["data"]["examples"]


def test_voice_clarification_retains_draft_and_fills_customer(client):
    result = interpret(client, "Sold 2 kg sugar on credit.")
    assert result["status"] == "clarification"
    assert "customer" in result["missing_fields"]
    assert result["intent"]["items"][0]["product_name"] == "Sugar"
    clarified = client.post(
        "/api/v1/voice/clarify",
        json={"intent": result["intent"], "answer": "Ramesh", "field": "customer"},
    )
    assert clarified.status_code == 200, clarified.text
    body = clarified.json()
    assert body["status"] == "draft"
    assert body["resolved"]["customer_name"] == "Ramesh"
    assert body["preview"]["outstanding_amount_paise"] == 8800


def test_unknown_product_asks_for_clarification(client):
    result = interpret(client, "Sold 2 kg chocolate to Ramesh on credit.")
    assert result["status"] == "clarification"
    assert any(field.startswith("product:") for field in result["missing_fields"])
    assert "could not find" in result["clarification_question"]


def test_expense_and_payment_commands(client):
    expense = interpret(client, "Paid 500 rupees electricity bill in cash.")
    assert expense["status"] == "draft"
    assert expense["intent"]["intent"] == "CREATE_EXPENSE"
    assert expense["intent"]["amount_paise"] == 50000
    assert expense["intent"]["category"] == "Electricity"
    assert expense["preview"]["transaction_type"] == "EXPENSE"

    # Create a credit sale first so a collection is valid.
    sale = interpret(client, "Ramesh-ku 2 kilo sugar credit-la podu.")
    preview = client.post(
        "/api/v1/transactions/preview",
        json={
            "transaction_type": "SALE",
            "items": [{"product_id": item["product_id"], "quantity": item["quantity"]} for item in sale["preview"]["items"]],
            "customer_id": sale["resolved"]["customer_id"],
            "payment_method": "credit",
        },
    ).json()
    client.post(
        "/api/v1/transactions/confirm",
        json={"draft_id": preview["draft_id"], "idempotency_key": "voice-payment-sale", "confirmed": True},
    )
    payment = interpret(client, "Ramesh paid 50 rupees through UPI.")
    assert payment["status"] == "draft"
    assert payment["intent"]["intent"] == "RECORD_CUSTOMER_PAYMENT"
    assert payment["intent"]["amount_paise"] == 5000
    assert payment["preview"]["account_changes"][0]["after_paise"] == 3800


def test_purchase_voice_command_extracts_price_and_partial_payment(client):
    result = interpret(client, "Bought 20 oil packets at 100 rupees each from Kumar Traders. Paid 1000 by UPI.")
    assert result["status"] == "draft"
    assert result["intent"]["intent"] == "CREATE_PURCHASE"
    assert result["intent"]["items"][0]["unit_price_paise"] == 10000
    assert result["intent"]["amount_paid_paise"] == 100000
    assert result["preview"]["total_paise"] == 200000
    assert result["preview"]["outstanding_amount_paise"] == 100000


def test_ai_failure_falls_back_to_local_parser(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    def explode(*args, **kwargs):
        raise httpx.ConnectError("provider down")
    monkeypatch.setattr("app.services.intent_parser.httpx.post", explode)
    result = interpret(client, "Sold 2 kg sugar for cash.")
    assert result["status"] == "draft"
    assert result["provider"] == "local"
    assert result["intent"]["items"][0]["product_name"] == "Sugar"


def test_invalid_ai_output_falls_back(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    class FakeResponse:
        def raise_for_status(self):
            return None
        def json(self):
            return {"choices": [{"message": {"content": "this is not json"}}]}
    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: FakeResponse())
    result = interpret(client, "Sold 1 tea packet for cash.")
    assert result["status"] == "draft"
    assert result["provider"] == "local"


def test_reasoning_model_token_budget_is_not_truncated(client, monkeypatch):
    """gpt-oss spends hidden reasoning tokens before the JSON answer.

    A small max_tokens made Groq reject the request with json_validate_failed,
    which silently downgraded every voice command to the local parser.
    """
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    seen: list[dict] = []

    class FakeResponse:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"intent": "CREATE_SALE", "language": "en", "items": '
                            '[{"product_name": "Sugar", "quantity": 2, "unit": "kg"}], '
                            '"payment_method": "cash"}'
                        }
                    }
                ]
            }

    def fake_post(url, **kwargs):
        seen.append(kwargs["json"])
        return FakeResponse()

    monkeypatch.setattr("app.services.intent_parser.httpx.post", fake_post)
    result = interpret(client, "Sold 2 kg sugar for cash.")
    assert result["provider"] == "groq"
    assert seen[0]["max_tokens"] >= 2048
    assert seen[0]["response_format"] == {"type": "json_object"}
    assert seen[0].get("reasoning_effort") == "low"


def test_provider_error_is_reported_instead_of_silent_fallback(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")

    class ErrorResponse:
        status_code = 400
        def json(self):
            return {"error": {"code": "json_validate_failed"}}

    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: ErrorResponse())
    result = interpret(client, "Sold 2 kg sugar for cash.")
    assert result["status"] == "draft"
    assert result["provider"] == "local"
    assert "unavailable" in result["provider_note"]
    assert "400" in result["provider_note"]


def test_provider_request_is_retried_once_on_rate_limit(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    calls: list[int] = []

    class RateLimited:
        status_code = 429
        def json(self):
            return {"error": {"code": "rate_limit_exceeded"}}

    class Ok:
        status_code = 200
        def json(self):
            return {
                "choices": [
                    {"message": {"content": '{"intent": "CREATE_SALE", "language": "en", "items": '
                                         '[{"product_name": "Sugar", "quantity": 1, "unit": "kg"}], '
                                         '"payment_method": "cash"}'}}
                ]
            }

    def fake_post(url, **kwargs):
        calls.append(1)
        return RateLimited() if len(calls) == 1 else Ok()

    monkeypatch.setattr("app.services.intent_parser.httpx.post", fake_post)
    monkeypatch.setattr("app.services.intent_parser.time.sleep", lambda *_: None)
    result = interpret(client, "Sold 1 kg sugar for cash.")
    assert len(calls) == 2
    assert result["provider"] == "groq"


def test_ai_prompt_lists_every_party_so_names_are_not_invented(client, monkeypatch):
    """Only the party already spotted in the text was sent to the model.

    The model then invented names it could not have known, for example
    "Kumar Supplier" for the seeded "Kumar Traders".
    """
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    prompts: list[str] = []

    class FakeResponse:
        status_code = 200
        def json(self):
            return {
                "choices": [
                    {"message": {"content": '{"intent": "CREATE_PURCHASE", "language": "en", '
                                         '"supplier_name": "Kumar Traders", '
                                         '"items": [{"product_name": "Rice", "quantity": 20, "unit": "kg"}], '
                                         '"payment_method": "unpaid"}'}}
                ]
            }

    def fake_post(url, **kwargs):
        prompts.append(kwargs["json"]["messages"][0]["content"])
        return FakeResponse()

    monkeypatch.setattr("app.services.intent_parser.httpx.post", fake_post)
    result = interpret(client, "Bought 20 kg rice from Kumar")
    assert len(prompts) == 1
    assert "Kumar Traders" in prompts[0]
    assert "Anand Distributors" in prompts[0]
    assert result["resolved"]["supplier_name"] == "Kumar Traders"


def test_short_spoken_name_resolves_to_the_saved_account(client, monkeypatch):
    """'from Kumar' must resolve to the seeded 'Kumar Traders' supplier."""
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")

    class FakeResponse:
        status_code = 200
        def json(self):
            return {
                "choices": [
                    {"message": {"content": '{"intent": "CREATE_PURCHASE", "language": "en", '
                                         '"supplier_name": "Kumar", '
                                         '"items": [{"product_name": "Rice", "quantity": 20, "unit": "kg"}], '
                                         '"payment_method": "unpaid"}'}}
                ]
            }

    monkeypatch.setattr("app.services.intent_parser.httpx.post", lambda *a, **k: FakeResponse())
    result = interpret(client, "Bought 20 kg rice from Kumar")
    assert result["status"] == "draft", result
    assert result["resolved"]["supplier_name"] == "Kumar Traders"


def test_transcription_without_key_has_actionable_error(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    response = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("sample.webm", b"not-real-audio", "audio/webm")},
    )
    assert response.status_code == 503
    assert detail_code(response) == "STT_NOT_CONFIGURED"
    assert "GROQ_API_KEY" in response.json()["detail"]["message"]


def test_transcription_rejects_empty_and_oversize_audio(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    empty = client.post("/api/v1/voice/transcribe", files={"audio": ("empty.webm", b"", "audio/webm")})
    assert empty.status_code == 422
    assert detail_code(empty) == "EMPTY_AUDIO"
    big = client.post(
        "/api/v1/voice/transcribe",
        files={"audio": ("big.webm", b"x" * (12 * 1024 * 1024 + 1), "audio/webm")},
    )
    assert big.status_code == 413


@pytest.mark.parametrize(("language", "hint"), [(None, None), ("ta", "ta"), ("mixed", None)])
def test_transcription_tamil_hint_and_mixed_auto_detection(client, monkeypatch, language, hint):
    from app.services import transcription

    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    transcript = "சர்க்கரை எவ்வளவு இருக்கு"

    class MockSpeechClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, *, data, **kwargs):
            assert data.get("language") == hint
            assert ("language" in data) == (hint is not None)
            return httpx.Response(200, json={"text": transcript})

    monkeypatch.setattr(transcription.httpx, "AsyncClient", MockSpeechClient)
    response = client.post(
        "/api/v1/voice/transcribe",
        data={"language": language} if language else {},
        files={"audio": ("sample.ogg", b"OggS mock recording", "audio/ogg")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["text"] == transcript
