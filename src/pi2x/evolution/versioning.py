"""Config/prompt version snapshots with rollback (Engine #4 support)."""
from __future__ import annotations

import hashlib
import os
import tempfile
import time
from pathlib import Path

from ..memory.store import now


class VersionManager:
    """Snapshots agent prompts and team config into the config_versions table.

    Promotion of an improvement first snapshots the CURRENT state (rollback
    point), then writes the new payload. Rollback restores the previous
    payload via temp-file + os.replace.
    """

    def __init__(self, memory, home: Path | None = None):
        self.memory = memory
        self.home = Path(home) if home else None

    def _resolve_target(self, kind: str, key: str) -> Path | None:
        if self.home is None:
            import sys

            candidates = [
                Path(os.getenv("PI2X_HOME", "")) if os.getenv("PI2X_HOME") else None,
                Path(__file__).resolve().parents[3],
                Path(sys.prefix),
            ]
            for candidate in candidates:
                if not candidate:
                    continue
                path = self._kind_path(candidate, kind, key)
                if path.is_file():
                    return path
            return None
        path = self._kind_path(self.home, kind, key)
        return path if path.is_file() else None

    @staticmethod
    def _kind_path(root: Path, kind: str, key: str) -> Path:
        if kind == "agent_prompt":
            return root / "agents" / f"{key}.md"
        return root / "config" / "team.toml"

    def snapshot(self, kind: str, key: str, promoted_from: str = "") -> str:
        path = self._resolve_target(kind, key)
        payload = path.read_text(encoding="utf-8") if path else ""
        version_id = hashlib.sha256(
            f"{kind}:{key}:{payload}:{time.time_ns()}".encode()
        ).hexdigest()[:16]
        self.memory.store.execute_write(
            """INSERT INTO config_versions
               (id, kind, key, payload, sha256, created_at, promoted_from)
               VALUES (?,?,?,?,?,?,?)""",
            (
                version_id, kind, key, payload,
                hashlib.sha256(payload.encode()).hexdigest(),
                now(), promoted_from,
            ),
        )
        return version_id

    def versions(self, kind: str | None = None, key: str | None = None) -> list[dict]:
        sql = "SELECT id, kind, key, sha256, created_at, promoted_from FROM config_versions"
        conditions, params = [], []
        if kind:
            conditions.append("kind=?")
            params.append(kind)
        if key:
            conditions.append("key=?")
            params.append(key)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY created_at DESC"
        return [dict(row) for row in self.memory.store.execute(sql, tuple(params))]

    def rollback(self, version_id: str) -> dict:
        rows = self.memory.store.execute(
            "SELECT * FROM config_versions WHERE id=?", (version_id,)
        )
        if not rows:
            raise KeyError(f"Config version not found: {version_id}")
        row = rows[0]
        payload = row["payload"]
        if hashlib.sha256(payload.encode()).hexdigest() != row["sha256"]:
            raise ValueError("Stored payload hash mismatch; refusing rollback")
        path = self._resolve_target(row["kind"], row["key"])
        if path is None:
            raise FileNotFoundError(
                f"Cannot locate live file for {row['kind']}:{row['key']}"
            )
        # Snapshot current state before overwriting, so rollback is reversible.
        self.snapshot(row["kind"], row["key"], promoted_from=f"pre-rollback:{version_id}")
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.rollback.", dir=str(path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        except Exception:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise
        self.memory.remember(
            f"Rolled back {row['kind']}:{row['key']} to version {version_id}",
            category="evolution", importance=4, tags=["rollback", version_id],
            source="version-manager",
        )
        return {"version_id": version_id, "kind": row["kind"], "key": row["key"],
                "restored": True}
