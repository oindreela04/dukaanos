"""Error types shared by the agent, tools and backend."""
from __future__ import annotations

from typing import Any


class DukaanError(Exception):
    """Base error carrying a machine code and a user-safe message."""

    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.retryable = retryable
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": self.details,
        }


class DomainError(DukaanError):
    """A business-rule failure raised by the backend (no record was written)."""


class ToolValidationError(DukaanError):
    """Tool arguments failed schema validation."""


class LLMInvalidOutput(DukaanError):
    """The language model did not return a usable structured intent."""


class SarvamConfigError(DukaanError):
    """SARVAM_API_KEY is missing or invalid configuration."""


class SarvamError(DukaanError):
    """An error returned by (or while calling) the Sarvam API."""

    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(code, message, retryable=retryable, details=details)
        self.status_code = status_code
        self.request_id = request_id
