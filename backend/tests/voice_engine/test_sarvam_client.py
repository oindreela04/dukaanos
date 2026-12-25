import asyncio
import base64
import json

import httpx
import pytest

from voice_engine.core.errors import SarvamConfigError, SarvamError
from voice_engine.sarvam.client import SarvamClient


class Sleeper:
    def __init__(self):
        self.delays = []

    async def __call__(self, delay):
        self.delays.append(delay)


def make_client(handler, **overrides):
    sleeper = Sleeper()
    client = SarvamClient(
        api_key=overrides.pop("api_key", "secret-key"),
        base_url="https://api.sarvam.ai",
        timeout=5,
        max_retries=overrides.pop("max_retries", 2),
        transport=httpx.MockTransport(handler),
        sleep=sleeper,
        **overrides,
    )
    return client, sleeper


def test_transcribe_sends_multipart_with_model_and_key():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(
            200,
            json={
                "request_id": "stt-1",
                "transcript": "রাহুলের কাছে কত টাকা বাকি?",
                "language_code": "bn-IN",
                "language_probability": 0.97,
            },
        )

    client, _ = make_client(handler)
    result = asyncio.run(client.transcribe(b"RIFFfakeaudio", filename="turn.webm", content_type="audio/webm"))

    assert result.transcript == "রাহুলের কাছে কত টাকা বাকি?"
    assert result.language_code == "bn-IN"
    assert result.language_probability == 0.97
    request = seen["request"]
    assert request.method == "POST"
    assert request.url.path == "/speech-to-text"
    assert request.headers["api-subscription-key"] == "secret-key"
    assert request.headers["content-type"].startswith("multipart/form-data")
    body = request.content
    assert b'name="file"' in body and b"RIFFfakeaudio" in body
    assert b'name="model"' in body and b"saaras:v4" in body
    assert b'name="language_code"' in body and b"unknown" in body
    assert b'name="mode"' in body and b"transcribe" in body


def test_chat_sends_v2_body_and_parses_content():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(
            200,
            json={
                "id": "chat-1",
                "model": "sarvam-105b",
                "choices": [
                    {"finish_reason": "stop", "message": {"role": "assistant", "content": '{"intent":"help"}'}}
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    client, _ = make_client(handler)
    response_format = {"type": "json_schema", "json_schema": {"name": "x", "strict": True, "schema": {"type": "object"}}}
    result = asyncio.run(
        client.chat(
            messages=[{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            response_format=response_format,
            temperature=0.1,
            max_tokens=600,
            reasoning_effort="low",
            session_id="conv-1",
        )
    )

    assert result.content == '{"intent":"help"}'
    assert result.finish_reason == "stop"
    assert result.request_id == "chat-1"
    request = seen["request"]
    assert request.url.path == "/v2/chat/completions"
    assert request.headers["api-subscription-key"] == "secret-key"
    assert request.headers["x-session-affinity"] == "conv-1"
    body = json.loads(request.content)
    assert body["model"] == "sarvam-105b"
    assert body["response_format"] == response_format
    assert body["reasoning_effort"] == "low"
    assert body["temperature"] == 0.1 and body["max_tokens"] == 600
    assert body["messages"][0]["role"] == "system"


def test_chat_omits_reasoning_effort_for_conversations_model():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client, _ = make_client(handler, llm_model="sarvam-105b-conversations")
    asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}], reasoning_effort="low"))
    assert "reasoning_effort" not in seen["body"]
    assert seen["body"]["model"] == "sarvam-105b-conversations"


def test_text_to_speech_decodes_base64_audio():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(200, json={"request_id": "tts-1", "audios": [base64.b64encode(b"MP3DATA").decode()]})

    client, _ = make_client(handler)
    result = asyncio.run(client.text_to_speech(text="লেনদেনটি সংরক্ষণ হয়েছে।", language_code="bn-IN"))

    assert result.audio_bytes == b"MP3DATA"
    assert result.content_type == "audio/mpeg"
    request = seen["request"]
    assert request.url.path == "/text-to-speech"
    body = json.loads(request.content)
    assert body["text"] == "লেনদেনটি সংরক্ষণ হয়েছে।"
    assert body["language_code"] == "bn-IN"
    assert body["model"] == "bulbul:v3"
    assert body["speaker"] == "shubh"
    assert body["output_audio_codec"] == "mp3"
    assert body["enable_preprocessing"] is True


def test_retry_on_429_then_success():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"error": {"code": "rate_limit_error", "message": "slow down"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client, sleeper = make_client(handler)
    result = asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}]))
    assert result.content == "{}"
    assert calls["n"] == 2
    assert len(sleeper.delays) == 1 and sleeper.delays[0] > 0


def test_retry_on_500_exhausts_and_raises_retryable_error():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, json={"error": {"code": "service_unavailable", "message": "overloaded", "request_id": "req-9"}})

    client, sleeper = make_client(handler, max_retries=2)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}]))
    assert calls["n"] == 3  # one attempt + two retries
    assert len(sleeper.delays) == 2
    assert exc.value.status_code == 503
    assert exc.value.request_id == "req-9"
    assert exc.value.retryable is True


def test_400_is_not_retried():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(400, json={"error": {"code": "invalid_request_error", "message": "bad parameter"}})

    client, sleeper = make_client(handler)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.transcribe(b"x"))
    assert calls["n"] == 1 and sleeper.delays == []
    assert exc.value.status_code == 400
    assert exc.value.code == "invalid_request_error"
    assert exc.value.retryable is False


def test_403_is_not_retried_and_is_reported():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(403, json={"error": {"code": "invalid_api_key_error", "message": "Invalid API key"}})

    client, _ = make_client(handler)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.text_to_speech(text="hi", language_code="en-IN"))
    assert calls["n"] == 1
    assert exc.value.status_code == 403
    assert exc.value.code == "invalid_api_key_error"


def test_network_error_is_retried_then_raised():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ConnectError("connection refused", request=request)

    client, sleeper = make_client(handler, max_retries=1)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}]))
    assert calls["n"] == 2
    assert len(sleeper.delays) == 1
    assert exc.value.code == "SARVAM_NETWORK_ERROR" and exc.value.retryable is True


def test_timeout_is_retried_then_raised():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ReadTimeout("timed out", request=request)

    client, _ = make_client(handler, max_retries=0)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}]))
    assert calls["n"] == 1
    assert exc.value.code == "SARVAM_TIMEOUT"


def test_missing_api_key_fails_before_any_request():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, json={})

    client, _ = make_client(handler, api_key="")
    with pytest.raises(SarvamConfigError):
        asyncio.run(client.chat(messages=[{"role": "user", "content": "x"}]))
    assert calls["n"] == 0


def test_malformed_success_body_is_reported():
    def handler(request):
        return httpx.Response(200, json={"unexpected": True})

    client, _ = make_client(handler)
    with pytest.raises(SarvamError) as exc:
        asyncio.run(client.transcribe(b"x"))
    assert exc.value.code == "SARVAM_BAD_RESPONSE"


def test_prism_decide_sends_systemone_request():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(
            200,
            json={
                "model": "sarvam-prism",
                "answers": {
                    "is_shop_command": {"type": "noul", "noul": 0.98},
                    "category": {
                        "type": "choice",
                        "choice": "sale_billing",
                        "confidence": 0.94,
                        "probabilities": {"sale_billing": 0.94, "other": 0.06},
                    },
                },
                "usage": {"input_tokens": 42, "output_tokens": 0},
            },
        )

    client, _ = make_client(handler)
    questions = {
        "is_shop_command": {"type": "noul", "instructions": "Valid shop command?"},
        "category": {
            "type": "choice",
            "instructions": "Pick category",
            "criteria": {"sale_billing": "Sale", "other": "Other"},
        },
    }
    result = asyncio.run(client.decide(state={"utterance": "Rahul ko 500 ka maal becha"}, questions=questions))

    assert result.model == "sarvam-prism"
    assert result.answers["is_shop_command"]["noul"] == 0.98
    assert result.answers["category"]["choice"] == "sale_billing"
    assert result.usage == {"input_tokens": 42, "output_tokens": 0}

    request = seen["request"]
    assert request.method == "POST"
    assert request.url.path == "/v2/systemone"
    assert request.headers["api-subscription-key"] == "secret-key"
    body = json.loads(request.content)
    assert body["model"] == "sarvam-prism"
    assert body["state"] == {"utterance": "Rahul ko 500 ka maal becha"}
    assert body["questions"] == questions
    # Sarvam Prism strictly forbids temperature, max_tokens, stream
    for forbidden in ("temperature", "max_tokens", "stream"):
        assert forbidden not in body

