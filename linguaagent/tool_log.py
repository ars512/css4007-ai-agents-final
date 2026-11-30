"""Execution log of tool calls, one JSON object per line (JSONL).

Only observable facts are logged: tool name, validated arguments, outcome, attempts and
duration. API keys never reach this module, and anything that looks like a secret is masked
as an extra safety net.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "tool_calls.jsonl"
_SECRET = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+\S+)")
MAX_VALUE_LENGTH = 200


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        value = _SECRET.sub("[REDACTED]", value)
        return value if len(value) <= MAX_VALUE_LENGTH else value[:MAX_VALUE_LENGTH] + "…"
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class ToolLogger:
    """Appends tool-call entries to a JSONL file. Logging problems never break the agent."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path or os.environ.get("TOOL_LOG_PATH") or DEFAULT_LOG_PATH)

    def log(
        self,
        request_id: str,
        tool: str,
        arguments: dict[str, Any] | None,
        raw_arguments: str,
        result: dict[str, Any],
        attempts: int,
        duration_ms: int,
    ) -> dict[str, Any]:
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "request_id": request_id,
            "tool": tool,
            "arguments": _redact(arguments) if arguments is not None else None,
            "rejected_raw_arguments": None if arguments is not None else _redact(raw_arguments),
            "outcome": "ok" if "error" not in result else result.get("error_type", "error"),
            "error": _redact(result.get("error")),
            "attempts": attempts,
            "duration_ms": duration_ms,
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass  # the answer matters more than the log line
        return entry
