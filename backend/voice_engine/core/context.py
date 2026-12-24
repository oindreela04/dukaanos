"""Conversation state: language, recent turns, pending confirmation, draft.

State is stored as JSON in SQLite so a pending confirmation survives a
restart and is shared by every FastAPI worker using the same database file.
A Redis-backed store can replace ``ConversationStore`` with the same methods.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from voice_engine.backend.db import Database


@dataclass
class TurnRecord:
    role: str
    text: str
    ts: str
    language: str | None = None
    intent: str | None = None
    status: str | None = None


@dataclass
class PendingAction:
    id: str
    intent: str
    tool: str
    arguments: dict[str, Any]
    language: str
    created_at: str
    expires_at: str
    duplicate_warning: bool = False
    preview: dict[str, Any] = field(default_factory=dict)


@dataclass
class Draft:
    intent: str
    fields: dict[str, Any]
    language: str
    missing: list[str]
    clarify_code: str | None
    attempts: int
    created_at: str
    expires_at: str
    clarify_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationState:
    conversation_id: str
    shop_id: str
    language: str = "en-IN"
    turns: list[TurnRecord] = field(default_factory=list)
    pending: PendingAction | None = None
    draft: Draft | None = None
    last_tool: dict[str, Any] | None = None
    turn_counter: int = 0
    updated_at: str = ""

    # ------------------------------------------------------------ serialise
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConversationState":
        turns = [TurnRecord(**t) for t in data.get("turns", [])]
        pending = PendingAction(**data["pending"]) if data.get("pending") else None
        draft = Draft(**data["draft"]) if data.get("draft") else None
        return cls(
            conversation_id=data["conversation_id"],
            shop_id=data["shop_id"],
            language=data.get("language", "en-IN"),
            turns=turns,
            pending=pending,
            draft=draft,
            last_tool=data.get("last_tool"),
            turn_counter=int(data.get("turn_counter", 0)),
            updated_at=data.get("updated_at", ""),
        )

    # --------------------------------------------------------------- helpers
    def add_turn(self, role: str, text: str, *, max_turns: int, **extra: Any) -> None:
        self.turns.append(TurnRecord(role=role, text=text, ts=extra.pop("ts", ""), **extra))
        if max_turns > 0 and len(self.turns) > max_turns:
            self.turns = self.turns[-max_turns:]

    def prune(self, now_iso: str) -> bool:
        """Drop expired pending/draft. Returns True when something was dropped."""
        dropped = False
        if self.pending is not None and self.pending.expires_at <= now_iso:
            self.pending = None
            dropped = True
        if self.draft is not None and self.draft.expires_at <= now_iso:
            self.draft = None
            dropped = True
        return dropped

    def snapshot(self) -> dict[str, Any]:
        """Public debug view (no internal preview payload)."""
        return {
            "conversation_id": self.conversation_id,
            "shop_id": self.shop_id,
            "language": self.language,
            "turn_counter": self.turn_counter,
            "pending": (
                {
                    "id": self.pending.id,
                    "intent": self.pending.intent,
                    "tool": self.pending.tool,
                    "arguments": self.pending.arguments,
                    "expires_at": self.pending.expires_at,
                }
                if self.pending
                else None
            ),
            "draft": (
                {"intent": self.draft.intent, "missing": self.draft.missing, "attempts": self.draft.attempts}
                if self.draft
                else None
            ),
            "turns": [asdict(t) for t in self.turns],
            "updated_at": self.updated_at,
        }


class ConversationStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, conversation_id: str) -> ConversationState | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT state_json FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        try:
            return ConversationState.from_dict(json.loads(row["state_json"]))
        except (ValueError, KeyError, TypeError):
            return None

    def save(self, state: ConversationState) -> None:
        conn = self.db.connect()
        try:
            conn.execute(
                "INSERT INTO conversations (id, shop_id, state_json, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET shop_id = excluded.shop_id, state_json = excluded.state_json, "
                "updated_at = excluded.updated_at",
                (
                    state.conversation_id,
                    state.shop_id,
                    json.dumps(state.to_dict(), ensure_ascii=False),
                    state.updated_at,
                ),
            )
        finally:
            conn.close()

    def delete(self, conversation_id: str) -> bool:
        conn = self.db.connect()
        try:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            conn.execute("DELETE FROM turn_requests WHERE conversation_id = ?", (conversation_id,))
            return cur.rowcount > 0
        finally:
            conn.close()

    # ------------------------------------------------------- turn replay cache
    def get_cached_turn(self, conversation_id: str, request_id: str) -> dict[str, Any] | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                "SELECT response_json FROM turn_requests WHERE conversation_id = ? AND request_id = ?",
                (conversation_id, request_id),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        try:
            data = json.loads(row["response_json"])
            return data if isinstance(data, dict) else None
        except ValueError:
            return None

    def cache_turn(self, conversation_id: str, request_id: str, response: dict[str, Any], now_iso: str) -> None:
        conn = self.db.connect()
        try:
            conn.execute(
                "INSERT INTO turn_requests (conversation_id, request_id, response_json, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(conversation_id, request_id) DO UPDATE SET response_json = excluded.response_json",
                (conversation_id, request_id, json.dumps(response, ensure_ascii=False), now_iso),
            )
        finally:
            conn.close()
