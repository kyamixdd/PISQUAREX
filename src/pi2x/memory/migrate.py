"""Idempotent JSONL journal to SQLite migration."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

from .store import SQLiteStore

log = logging.getLogger(__name__)


def _record_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def load_jsonl_records(journal_path: Path) -> list[dict]:
    if not journal_path.exists():
        return []
    records = []
    for line in journal_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                records.append(obj)
        except json.JSONDecodeError:
            log.warning("Skipping malformed journal line")
    return records


def migrate_jsonl_to_sqlite(journal_path: Path, store: SQLiteStore) -> dict:
    """Import JSONL records into SQLite. Idempotent via a manifest in meta."""
    manifest_raw = store.get_meta("jsonl_migration")
    if manifest_raw:
        manifest = json.loads(manifest_raw)
        if journal_path.exists():
            current_sha = hashlib.sha256(
                journal_path.read_bytes()
            ).hexdigest()
            if manifest.get("journal_sha256") == current_sha:
                return {
                    "migrated": 0,
                    "skipped": manifest.get("migrated", 0),
                    "reason": "already migrated (manifest matches journal)",
                }
    records = load_jsonl_records(journal_path)
    now_ts = time.time()
    migrated = 0
    duplicates = 0
    rows = []
    for rec in records:
        content = str(rec.get("content", "")).strip()
        if not content:
            continue
        category = str(rec.get("category", "note"))
        if category not in (
            "identity", "episodic", "semantic", "procedural",
            "failure", "evolution", "workflow", "note",
        ):
            category = "note"
        rows.append((
            str(rec.get("id") or hashlib.sha256(
                f"{now_ts}:{content}".encode()
            ).hexdigest()[:16]),
            category,
            "active",
            max(1, min(5, int(rec.get("importance", 3) or 3))),
            json.dumps(list(rec.get("tags", []))[:20], ensure_ascii=False),
            str(rec.get("source", "agent"))[:100],
            None,
            None,
            content,
            _record_hash(content),
            1,
            None,
            float(rec.get("timestamp", now_ts) or now_ts),
            float(rec.get("timestamp", now_ts) or now_ts),
        ))
    if rows:
        # content_hash UNIQUE dedup: insert-or-ignore, count inserted vs dupes
        before = store.execute("SELECT COUNT(*) c FROM memories")[0]["c"]
        store.executemany_write(
            """INSERT OR IGNORE INTO memories
               (id, category, status, importance, tags, source, agent_id,
                project, content, content_hash, version, superseded_by,
                created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            rows,
        )
        after = store.execute("SELECT COUNT(*) c FROM memories")[0]["c"]
        migrated = after - before
        duplicates = len(rows) - migrated
    journal_sha = (
        hashlib.sha256(journal_path.read_bytes()).hexdigest()
        if journal_path.exists() else ""
    )
    store.set_meta("jsonl_migration", json.dumps({
        "journal_sha256": journal_sha,
        "migrated": migrated,
        "duplicates": duplicates,
        "records_seen": len(records),
        "migrated_at": now_ts,
    }))
    return {
        "migrated": migrated,
        "duplicates": duplicates,
        "records_seen": len(records),
    }
