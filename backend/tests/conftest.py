"""Shared pytest fixtures: isolated SQLite DB per test, FastAPI TestClient, and embedded VoiceAgent with FakeSarvam."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db, make_engine
from app.main import create_app
from app.services.voice_backend_adapter import VoiceBackendAdapter
from tests.voice_engine.fakes import FakeSarvam
from voice_engine.backend.db import Database as VoiceStateDB
from voice_engine.bootstrap import build_agent
from voice_engine.config import Settings as VoiceSettings
from voice_engine.core.context import ConversationStore


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "test_dukaanos.db"
    voice_state_file = tmp_path / "test_voice_state.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    fake_sarvam = FakeSarvam()
    voice_settings = VoiceSettings(
        sarvam_api_key="test-key",
        db_path=str(voice_state_file),
        tts_enabled=True,
    )
    store_db = VoiceStateDB(str(voice_state_file))
    store_db.init_schema()
    adapter = VoiceBackendAdapter(
        session_factory=TestingSessionLocal,
        timezone_name="Asia/Kolkata",
        duplicate_window_seconds=600,
    )
    agent = build_agent(
        voice_settings,
        sarvam=fake_sarvam,
        backend=adapter,
        store=ConversationStore(store_db),
    )

    app = create_app()
    app.state.voice_agent = agent

    def override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "sarvam": fake_sarvam,
            "db_file": db_file,
            "session_factory": TestingSessionLocal,
        }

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
