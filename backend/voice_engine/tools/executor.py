"""Tool execution: validate arguments, run the backend, never lie about success."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from voice_engine.core.errors import DomainError
from voice_engine.tools.registry import get_tool

logger = logging.getLogger(__name__)


@dataclass
class ToolErrorInfo:
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "details": self.details,
        }


@dataclass
class ToolResult:
    ok: bool
    tool: str
    data: dict[str, Any] | None = None
    error: ToolErrorInfo | None = None
    duplicate: bool = False


def _validation_details(exc: ValidationError) -> dict[str, Any]:
    errors = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", ()))
        errors.append({"field": loc, "message": str(err.get("msg", "invalid"))})
    return {"errors": errors}


class ToolExecutor:
    def __init__(self, backend: Any) -> None:
        self.backend = backend

    def _validate(self, tool_name: str, raw_args: dict[str, Any]) -> tuple[dict[str, Any] | None, ToolResult | None]:
        spec = get_tool(tool_name)
        try:
            model = spec.input_model.model_validate(raw_args or {})
        except ValidationError as exc:
            return None, ToolResult(
                ok=False,
                tool=tool_name,
                error=ToolErrorInfo("INVALID_ARGUMENTS", "Tool arguments failed validation.", details=_validation_details(exc)),
            )
        return model.model_dump(mode="json"), None

    def execute(
        self,
        tool_name: str,
        raw_args: dict[str, Any],
        *,
        shop_id: str,
        idempotency_key: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> ToolResult:
        args, failure = self._validate(tool_name, raw_args)
        if failure is not None:
            return failure
        try:
            out = self.backend.execute_tool(
                tool_name,
                shop_id,
                args,
                idempotency_key=idempotency_key,
                context=context or {},
            )
        except DomainError as exc:
            return ToolResult(ok=False, tool=tool_name, error=ToolErrorInfo(exc.code, exc.message, exc.retryable, exc.details))
        except Exception as exc:  # noqa: BLE001 - the agent must never crash on a backend fault
            logger.exception("Backend tool %s failed unexpectedly", tool_name)
            return ToolResult(
                ok=False,
                tool=tool_name,
                error=ToolErrorInfo("BACKEND_ERROR", f"Unexpected backend error: {exc}", retryable=True),
            )
        data = out.get("data") if isinstance(out, dict) else None
        if not isinstance(data, dict):
            return ToolResult(ok=False, tool=tool_name, error=ToolErrorInfo("BACKEND_ERROR", "Backend returned no data.", retryable=True))
        return ToolResult(ok=True, tool=tool_name, data=data, duplicate=bool(out.get("duplicate")))

    def preflight(
        self,
        tool_name: str,
        raw_args: dict[str, Any],
        *,
        shop_id: str,
        context: dict[str, Any] | None = None,
    ) -> ToolResult:
        args, failure = self._validate(tool_name, raw_args)
        if failure is not None:
            return failure
        try:
            data = self.backend.preflight(tool_name, shop_id, args, context=context or {})
        except DomainError as exc:
            return ToolResult(ok=False, tool=tool_name, error=ToolErrorInfo(exc.code, exc.message, exc.retryable, exc.details))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Preflight for %s failed unexpectedly", tool_name)
            return ToolResult(
                ok=False,
                tool=tool_name,
                error=ToolErrorInfo("BACKEND_ERROR", f"Unexpected backend error: {exc}", retryable=True),
            )
        return ToolResult(ok=True, tool=tool_name, data=data if isinstance(data, dict) else {})
