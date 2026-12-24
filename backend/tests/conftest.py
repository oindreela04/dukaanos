"""Shared pytest fixtures: isolated temp SQLite DB per test, FastAPI TestClient, and a deterministic Sarvam test double."""
import base64
import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database import Base, get_db, make_engine
from app.main import create_app
from app.services.sarvam_service import SarvamClient

FAKE_WAV_B64 = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVEfmt ").decode()


class MockSarvamRouter:
    """Deterministic HTTP transport stub for Sarvam REST APIs used in unit/integration tests."""

    def __init__(self):
        self.stt_transcript = ""
        self.stt_lang = "bn-IN"
        self.next_tool_call: tuple[str, dict] | None = None
        self.tool_queue: list[tuple[str, dict]] = []
        self.fail_kind: int | None = None
        self.calls: list[str] = []

    def queue_tool(self, name: str, args: dict):
        self.tool_queue.append((name, args))

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if self.fail_kind:
            return httpx.Response(self.fail_kind, json={"error": {"message": "Simulated failure"}})

        if path == "/speech-to-text":
            return httpx.Response(
                200,
                json={
                    "request_id": "req_stt_1",
                    "transcript": self.stt_transcript,
                    "language_code": self.stt_lang,
                    "language_probability": 0.99,
                },
            )
        if path == "/v2/chat/completions":
            if self.tool_queue:
                name, args = self.tool_queue.pop(0)
            elif self.next_tool_call:
                name, args = self.next_tool_call
            else:
                name, args = ("unknown_intent", {"clarification_question": "Could you repeat that?"})
            return httpx.Response(
                200,
                json={
                    "id": "chat_1",
                    "object": "chat.completion",
                    "created": 1700000000,
                    "model": "sarvam-105b",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 25},
                },
            )
        if path == "/text-to-speech":
            return httpx.Response(200, json={"request_id": "req_tts_1", "audios": [FAKE_WAV_B64]})
        return httpx.Response(404, json={"detail": "Not found"})


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "test_dukaanos.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    mock_sarvam = MockSarvamRouter()
    settings = Settings(sarvam_api_key="test-key", database_url=f"sqlite:///{db_file}")

    app = create_app()

    def override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db

    with TestClient(app) as client:
        # Replace SarvamClient with mock-transport SarvamClient
        app.state.sarvam = SarvamClient(settings, transport=httpx.MockTransport(mock_sarvam.handler))
        yield {"client": client, "sarvam": mock_sarvam, "db_file": db_file, "session_factory": TestingSessionLocal}

    engine.dispose()


def register_shop(client: TestClient, email: str, shop_name: str = "Maa Tara Kirana", lang: str = "bn-IN") -> dict:
    r = client.post(
        "/api/auth/register",
        json={
            "shop_name": shop_name,
            "owner_name": "Test Owner",
            "email": email,
            "password": "password123",
            "phone": "9876543210",
            "preferred_language": lang,
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {"headers": {"Authorization": f"Bearer {data['token']}"}, "user": data["user"], "shop": data["shop"]}


def req_id() -> str:
    return str(uuid.uuid4())
