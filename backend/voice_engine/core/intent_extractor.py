"""Structured intent extraction: shopkeeper utterance -> ExtractedIntent."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from voice_engine.config import Settings
from voice_engine.core.errors import LLMInvalidOutput
from voice_engine.core.intent_schema import EXTRACTION_RESPONSE_FORMAT, ExtractedIntent

logger = logging.getLogger(__name__)

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"
_PROMPT_CACHE: dict[str, str] = {}


def load_prompt(name: str, prompt_dir: Path | None = None) -> str:
    key = str((prompt_dir or PROMPT_DIR) / name)
    if key not in _PROMPT_CACHE:
        _PROMPT_CACHE[key] = (Path(prompt_dir or PROMPT_DIR) / name).read_text(encoding="utf-8")
    return _PROMPT_CACHE[key]


def _format_history(history: list[Any] | None, max_turns: int = 6) -> str:
    if not history:
        return "(none)"
    lines: list[str] = []
    for turn in history[-max_turns:]:
        role = getattr(turn, "role", None) or (turn.get("role") if isinstance(turn, dict) else "?")
        text = getattr(turn, "text", None) or (turn.get("text") if isinstance(turn, dict) else "")
        lang = getattr(turn, "language", None) or (turn.get("language") if isinstance(turn, dict) else None)
        speaker = "shopkeeper" if role == "user" else "assistant"
        suffix = f" [{lang}]" if lang else ""
        lines.append(f"- {speaker}{suffix}: {text}")
    return "\n".join(lines)


def _strip_code_fence(content: str) -> str:
    """Tolerate ```json ... ``` even though the schema asks for bare JSON."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


class IntentExtractor:
    def __init__(self, client: Any, settings: Settings, prompt_dir: Path | None = None) -> None:
        self.client = client
        self.settings = settings
        self._template = load_prompt("intent_extraction.md", prompt_dir)

    def _system_prompt(self, *, now: datetime, shop_name: str, language: str) -> str:
        return (
            self._template.replace("{{CURRENT_DATETIME}}", now.isoformat(timespec="seconds"))
            .replace("{{CURRENT_DATE}}", now.date().isoformat())
            .replace("{{SHOP_NAME}}", shop_name or "the shop")
            .replace("{{LANGUAGE}}", language)
        )

    @staticmethod
    def _user_message(transcript: str, draft: dict[str, Any] | None, history: list[Any] | None) -> str:
        parts = []
        if draft:
            parts.append("PARTIAL_REQUEST: " + json.dumps(draft, ensure_ascii=False, separators=(",", ":")))
        parts.append("RECENT_CONVERSATION:\n" + _format_history(history))
        parts.append('SHOPKEEPER_SAID: "' + transcript.replace('"', "'") + '"')
        return "\n\n".join(parts)

    async def extract(
        self,
        transcript: str,
        *,
        language: str,
        draft: dict[str, Any] | None = None,
        history: list[Any] | None = None,
        now: datetime,
        shop_name: str = "",
    ) -> ExtractedIntent:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system_prompt(now=now, shop_name=shop_name, language=language)},
            {"role": "user", "content": self._user_message(transcript, draft, history)},
        ]
        model = self.settings.llm_model
        reasoning = self.settings.llm_reasoning_effort or None
        if model.endswith("-conversations"):
            reasoning = None

        last_error: Exception | None = None
        for attempt in range(2):
            result = await self.client.chat(
                messages=messages,
                model=model,
                response_format=EXTRACTION_RESPONSE_FORMAT,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
                reasoning_effort=reasoning,
            )
            content = (result.content or "").strip()
            try:
                data = json.loads(_strip_code_fence(content))
                if not isinstance(data, dict):
                    raise ValueError("model output is not a JSON object")
                return ExtractedIntent.model_validate(data)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = exc
                logger.warning("Intent extraction attempt %s produced invalid JSON: %s", attempt + 1, exc)
                messages = messages + [
                    {"role": "assistant", "content": content[:4000] or "(empty)"},
                    {
                        "role": "user",
                        "content": "That was not a valid JSON object for the required schema. "
                        "Return only the JSON object, with every field present.",
                    },
                ]
        raise LLMInvalidOutput(
            "LLM_INVALID_OUTPUT",
            f"The language model did not return a valid structured intent: {last_error}",
        )
