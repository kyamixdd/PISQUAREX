"""Structured, secret-redacting application logging for CLI and MCP entry points."""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import UTC, datetime
from typing import Any

_SECRET_VALUE = re.compile(
    r"(?i)(api[_-]?key|token|secret|password)([\"']?\s*[:=]\s*)"
    r"(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_TOKEN_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|"
    r"github_pat_[A-Za-z0-9_]{12,})"
)
_STRUCTURED_FIELDS = (
    "event", "operation", "target", "session_id", "task_id", "agent_id",
    "resource", "pid",
)


def _redact(value: str) -> str:
    value = _SECRET_VALUE.sub(r"\1\2[REDACTED]", value)
    return _TOKEN_VALUE.sub("[REDACTED_TOKEN]", value)


class JsonLinesFormatter(logging.Formatter):
    """Format each log record as one timestamped JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": _redact(record.getMessage()),
        }
        for field in _STRUCTURED_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = _redact(value) if isinstance(value, str) else value
        if record.exc_info:
            entry["exception"] = _redact(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=True, separators=(",", ":"))


def configure_logging() -> None:
    """Install the default JSON-lines stderr handler without overriding hosts."""
    root = logging.getLogger()
    if root.handlers:
        return
    level_name = os.getenv("PI2X_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    if not isinstance(level, int):
        level = logging.WARNING
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonLinesFormatter())
    root.addHandler(handler)
    root.setLevel(level)
