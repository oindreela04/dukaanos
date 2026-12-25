"""HTTP API tests against the FastAPI app with the fake Sarvam client."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from voice_engine.main import create_app
from voice_engine.sarvam.client import STTResult
from tests.voice_engine.fakes import make_env, seed_product


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


@pytest.fixture
def client(env):
    app = create_app(settings=env.settings, sarvam=env.fake, backend=env.backend, store=env.store)
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["sarvam_configured"] is True
    assert body["models"] == {"stt": "saaras:v4", "prism": "sarvam-prism", "llm": "sarvam-105b", "tts": "bulbul:v3"}


def test_tools_endpoint_lists_17_tools(client):
    response = client.get("/api/v1/tools")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 17
    names = {t["name"] for t in body["tools"]}
    assert {"add_sale", "record_payment", "get_customer_balance", "check_inventory"} <= names
    sale = next(t for t in body["tools"] if t["name"] == "add_sale")
    assert sale["requires_confirmation"] is True and sale["read_only"] is False
    assert "input_schema" in sale and "validation_rules" in sale and "returns" in sale


def test_text_turn_confirm_and_conversation_lifecycle(client, env):
    env.fake.queue(
        "add_sale", language="bn-IN", customer_name="Rahul", total_amount="500",
        payment_received="200", payment_status="partial",
    )
    response = client.post(
        "/api/v1/text/turn",
        json={"shop_id": "shop1", "text": "রাহুলকে ৫০০ টাকার মাল বিক্রি করেছি, ২০০ টাকা দিয়েছে।", "speak": True},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_confirmation"
    assert body["confirmation"]["id"].startswith("cfm_")
    assert body["reply_audio_base64"] and body["reply_audio_mime"] == "audio/mpeg"
    conversation_id = body["conversation_id"]

    snapshot = client.get(f"/api/v1/conversations/{conversation_id}")
    assert snapshot.status_code == 200
    assert snapshot.json()["pending"]["intent"] == "add_sale"
    assert snapshot.json()["language"] == "bn-IN"

    confirmed = client.post(
        "/api/v1/confirm",
        json={
            "shop_id": "shop1",
            "conversation_id": conversation_id,
            "confirmation_id": body["confirmation"]["id"],
            "decision": "confirm",
            "speak": False,
        },
    )
    assert confirmed.status_code == 200
    confirmed_body = confirmed.json()
    assert confirmed_body["status"] == "completed"
    assert confirmed_body["tool"]["ok"] is True
    assert "৩০০" in confirmed_body["reply_text"]

    again = client.post(
        "/api/v1/confirm",
        json={
            "shop_id": "shop1",
            "conversation_id": conversation_id,
            "confirmation_id": body["confirmation"]["id"],
            "decision": "confirm",
            "speak": False,
        },
    )
    assert again.status_code == 200
    assert again.json()["tool"]["duplicate"] is True

    deleted = client.delete(f"/api/v1/conversations/{conversation_id}")
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert client.get(f"/api/v1/conversations/{conversation_id}").status_code == 404


def test_voice_turn_with_audio_multipart(client, env):
    seed_product(env, "shop1", "Chini", "kg", "20")
    env.fake.stt_result = STTResult(transcript="চিনির স্টক কত?", language_code="bn-IN", language_probability=0.99)
    env.fake.queue("check_inventory", language="bn-IN", product_name="Chini")

    response = client.post(
        "/api/v1/voice/turn",
        data={"shop_id": "shop1", "speak": "false"},
        files={"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["input_mode"] == "audio"
    assert body["transcript"] == "চিনির স্টক কত?"
    assert body["status"] == "completed"
    assert "২০" in body["reply_text"]
    assert body["reply_audio_base64"] is None  # speak=false
    assert env.fake.stt_calls[0]["filename"] == "clip.webm"


def test_voice_turn_rejects_empty_audio(client):
    response = client.post(
        "/api/v1/voice/turn",
        data={"shop_id": "shop1"},
        files={"audio": ("empty.webm", b"", "audio/webm")},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "EMPTY_AUDIO"


def test_turn_without_audio_or_text_is_422(client):
    response = client.post("/api/v1/voice/turn", data={"shop_id": "shop1"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "EMPTY_INPUT"


def test_oversized_audio_is_413(tmp_path):
    env = make_env(tmp_path, max_audio_bytes=8)
    app = create_app(settings=env.settings, sarvam=env.fake, backend=env.backend, store=env.store)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/voice/turn",
            data={"shop_id": "shop1"},
            files={"audio": ("big.webm", b"0123456789", "audio/webm")},
        )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "AUDIO_TOO_LARGE"


def test_conversation_shop_mismatch_is_409(client, env):
    env.fake.queue("help", language="en-IN")
    first = client.post("/api/v1/text/turn", json={"shop_id": "shop1", "text": "help", "speak": False})
    conversation_id = first.json()["conversation_id"]
    second = client.post(
        "/api/v1/text/turn",
        json={"shop_id": "shop2", "text": "help", "speak": False, "conversation_id": conversation_id},
    )
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "CONVERSATION_SHOP_MISMATCH"


def test_confirm_unknown_conversation_is_404(client):
    response = client.post(
        "/api/v1/confirm",
        json={"shop_id": "shop1", "conversation_id": "conv_missing", "confirmation_id": "cfm_x", "decision": "confirm"},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CONVERSATION_NOT_FOUND"


def test_request_id_replay_through_http(client, env):
    env.fake.queue("help", language="en-IN")
    payload = {"shop_id": "shop1", "text": "help", "speak": False, "request_id": "req-77"}
    first = client.post("/api/v1/text/turn", json=payload).json()
    payload["conversation_id"] = first["conversation_id"]
    second = client.post("/api/v1/text/turn", json=payload).json()
    assert second["duplicate_request"] is True
    assert second["turn_id"] == first["turn_id"]
    assert len(env.fake.chat_calls) == 1


def test_text_turn_validation(client):
    response = client.post("/api/v1/text/turn", json={"shop_id": "shop1", "text": ""})
    assert response.status_code == 422
    response = client.post("/api/v1/text/turn", json={"shop_id": "shop1", "text": "help", "unexpected": 1})
    assert response.status_code == 422
