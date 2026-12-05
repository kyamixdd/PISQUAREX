"""Permission levels and local audit records for runtime tools."""
from __future__ import annotations

import json
import os
import threading
import time
from enum import IntEnum
from pathlib import Path


class PermissionLevel(IntEnum):
    READ_ONLY = 0
    WORKSPACE_EDITING = 1
    EXTENDED_EXECUTION = 2
    PRIVILEGED = 3

    @classmethod
    def parse(cls, value: str) -> PermissionLevel:
        normalized = value.strip().lower().replace("_", "-")
        names = {
            "read-only": cls.READ_ONLY,
            "workspace-editing": cls.WORKSPACE_EDITING,
            "extended-execution": cls.EXTENDED_EXECUTION,
            "privileged": cls.PRIVILEGED,
        }
        try:
            return names[normalized]
        except KeyError as exc:
            raise ValueError(f"Unknown permission level: {value}") from exc


_CAPABILITY_LEVELS = {
    "workspace_read": PermissionLevel.READ_ONLY,
    "workspace_write": PermissionLevel.WORKSPACE_EDITING,
    "command_execute": PermissionLevel.EXTENDED_EXECUTION,
    "desktop_automation": PermissionLevel.EXTENDED_EXECUTION,
    "browser_automation": PermissionLevel.EXTENDED_EXECUTION,
    "mcp_connect": PermissionLevel.EXTENDED_EXECUTION,
    "mcp_tool_execute": PermissionLevel.EXTENDED_EXECUTION,
    "privileged_operation": PermissionLevel.PRIVILEGED,
}
_DEFAULT_APPROVALS = {
    "workspace_write", "command_execute", "desktop_automation",
    "browser_automation", "mcp_connect", "mcp_tool_execute",
    "privileged_operation",
}


class PermissionManager:
    """Evaluate tool permission gates and append decisions to a local audit log."""

    def __init__(
        self, workspace_root: Path, configured_level: str | None = None,
        approval_required: list[str] | None = None,
    ):
        self.root = Path(workspace_root).resolve()
        env_level = os.getenv("PI2X_PERMISSION_LEVEL")
        if env_level:
            self.level = PermissionLevel.parse(env_level)
        elif configured_level is not None:
            self.level = PermissionLevel.parse(configured_level)
        elif (
            os.getenv("PI2X_COMMANDS_ENABLED", "").lower() == "true"
            and os.getenv("PI2X_COMMANDS_CONSENT", "") == "I_ALLOW_WORKSPACE_COMMANDS"
        ):
            self.level = PermissionLevel.EXTENDED_EXECUTION
        elif (
            os.getenv("PI2X_WRITES_ENABLED", "").lower() == "true"
            and os.getenv("PI2X_WRITES_CONSENT", "") == "I_ALLOW_WORKSPACE_WRITES"
        ):
            self.level = PermissionLevel.WORKSPACE_EDITING
        else:
            self.level = PermissionLevel.READ_ONLY
        self.approval_required = set(
            _DEFAULT_APPROVALS if approval_required is None else approval_required
        )
        unknown = self.approval_required - set(_CAPABILITY_LEVELS)
        if unknown:
            raise ValueError(f"Unknown approval capabilities: {sorted(unknown)}")
        self.audit_path = self.root / ".pi2x" / "audit.jsonl"
        self._lock = threading.Lock()

    def authorize(
        self, capability: str, *, enabled: bool = True, consented: bool = True,
        target: str = "",
    ) -> bool:
        required = _CAPABILITY_LEVELS.get(capability)
        if required is None:
            raise ValueError(f"Unknown permission capability: {capability}")
        needs_approval = capability in self.approval_required or capability == "privileged_operation"
        allowed = self.level >= required and enabled and (consented or not needs_approval)
        reason = "allowed" if allowed else (
            "disabled by configuration" if not enabled else
            "explicit consent is missing" if not consented else
            f"requires {required.name.lower().replace('_', '-')} permission"
        )
        if enabled and needs_approval and not consented:
            self.record(
                "approval_request", target, "pending",
                f"{capability} requires explicit human consent",
            )
        self.record(capability, target, "allow" if allowed else "deny", reason)
        return allowed

    def record(
        self, operation: str, target: str, decision: str, reason: str = "",
    ) -> None:
        entry = {
            "timestamp": time.time(),
            "permission_level": self.level.name.lower().replace("_", "-"),
            "operation": operation[:80],
            "target": target[:240],
            "decision": decision[:20],
            "reason": reason[:240],
        }
        encoded = json.dumps(entry, ensure_ascii=True) + "\n"
        with self._lock:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            with self.audit_path.open("a", encoding="utf-8") as handle:
                handle.write(encoded)
                handle.flush()