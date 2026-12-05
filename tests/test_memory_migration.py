import json

from pi2x.memory import ProjectMemory
from pi2x.memory.migrate import migrate_jsonl_to_sqlite
from pi2x.memory.store import SQLiteStore


def _write_journal(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for rec in records:
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")


def test_migration_imports_jsonl_records(tmp_path):
    journal = tmp_path / ".pi2x" / "memory.jsonl"
    journal.parent.mkdir(parents=True)
    _write_journal(journal, [
        {"id": "abc123", "timestamp": 1700000000.0, "category": "workflow",
         "importance": 4, "tags": ["session"], "source": "boss",
         "content": "Workflow started: legacy note"},
        {"id": "def456", "timestamp": 1700000001.0, "category": "bug",
         "importance": 3, "tags": [], "source": "agent",
         "content": "Reproduced bug: login 500"},
        "not json at all",
    ])
    store = SQLiteStore(tmp_path / ".pi2x" / "memory.db")
    result = migrate_jsonl_to_sqlite(journal, store)
    assert result["migrated"] == 2
    assert result["records_seen"] == 2  # malformed line skipped before counting
    rows = store.execute("SELECT content FROM memories ORDER BY created_at")
    assert any("legacy note" in r["content"] for r in rows)
    store.close()


def test_migration_is_idempotent(tmp_path):
    journal = tmp_path / ".pi2x" / "memory.jsonl"
    journal.parent.mkdir(parents=True)
    _write_journal(journal, [
        {"id": "x1", "timestamp": 1700000000.0, "category": "note",
         "importance": 3, "tags": [], "source": "agent", "content": "only note"},
    ])
    store = SQLiteStore(tmp_path / ".pi2x" / "memory.db")
    first = migrate_jsonl_to_sqlite(journal, store)
    second = migrate_jsonl_to_sqlite(journal, store)
    assert first["migrated"] == 1
    assert second["migrated"] == 0
    assert "already migrated" in second["reason"]
    store.close()


def test_facade_auto_migrates_existing_journal(tmp_path):
    state = tmp_path / ".pi2x"
    state.mkdir()
    _write_journal(state / "memory.jsonl", [
        {"id": "k1", "timestamp": 1700000000.0, "category": "decision",
         "importance": 5, "tags": ["db"], "source": "agent",
         "content": "Decision: keep SQLite as memory source of truth"},
    ])
    # The facade migrates on init.
    memory = ProjectMemory(tmp_path)
    hits = memory.retrieve("SQLite source of truth")
    assert hits and "SQLite" in hits[0]["content"]
    # Check if migration manifest was created, indicating it ran.
    assert (state / "memory.db").exists()
