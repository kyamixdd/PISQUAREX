import json

import pytest

from pi2x.memory import ProjectMemory
from pi2x.memory.knowledge import KnowledgeGraph
from pi2x.memory.store import SQLiteStore


def test_store_schema_and_dedup(tmp_path):
    memory = ProjectMemory(tmp_path)
    first = memory.remember("Use pytest for regression coverage", category="procedural")
    duplicate = memory.remember("Use pytest for regression coverage", category="procedural")
    assert first["id"] == duplicate["id"]
    records = memory.records()
    contents = [r["content"] for r in records]
    assert contents.count("Use pytest for regression coverage") == 1


def test_memory_status_categories_and_knowledge_edges(tmp_path):
    memory = ProjectMemory(tmp_path)
    a = memory.remember("Verified: tests pass after refactor", status="verified")
    b = memory.remember("Assumption: provider X supports tools")
    graph = KnowledgeGraph(memory.store)
    edge = graph.add_edge(a["id"], "supports", b["id"], confidence=0.4, provenance="test")
    edges = graph.edges_for(a["id"])
    assert any(e["id"] == edge.id for e in edges)
    stats = graph.stats()
    assert stats["total"] >= 2
    assert "verified" in stats["by_status"]


def test_dedup_at_write_time(tmp_path):
    memory = ProjectMemory(tmp_path)
    memory.remember("duplicate body", category="note")
    memory.remember("duplicate body", category="note")
    # content_hash UNIQUE means the second identical note is a no-op
    rows = [r for r in memory.records() if r["content"] == "duplicate body"]
    assert len(rows) == 1


def test_remember_propagates_storage_errors(tmp_path, monkeypatch):
    memory = ProjectMemory(tmp_path)

    def fail_write(*args, **kwargs):
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr(memory.store, "execute_write", fail_write)
    with pytest.raises(RuntimeError, match="storage unavailable"):
        memory.remember("must not be silently lost")


def test_project_memory_close_is_idempotent(tmp_path):
    memory = ProjectMemory(tmp_path)

    memory.close()
    memory.close()

    assert memory._closed is True


def test_consolidation_supersedes(tmp_path):
    memory = ProjectMemory(tmp_path)
    rec = memory.remember("v1: deploy via script A")
    graph = KnowledgeGraph(memory.store)
    merged = graph.consolidate(rec["id"], "v2: deploy via script B (supersedes A)")
    rows = memory.retrieve("deploy", 5)
    superseded = [r for r in rows if r["id"] == rec["id"]]
    assert superseded and superseded[0]["status"] == "historical"
    assert any(r["id"] == merged.id and r["status"] != "archived" for r in rows)


def test_archive_and_outdated_marks(tmp_path):
    memory = ProjectMemory(tmp_path)
    rec = memory.remember("temp note")
    graph = KnowledgeGraph(memory.store)
    graph.mark_outdated(rec["id"])
    assert memory.retrieve("temp note")[0]["status"] == "outdated"
    graph.archive(rec["id"])
    assert memory.retrieve("temp note")[0]["status"] == "archived"


def test_retrieval_respects_filters_and_limit(tmp_path):
    memory = ProjectMemory(tmp_path)
    for i in range(30):
        memory.remember(f"perf note {i}", category="evolution", importance=2)
    memory.remember("database migration recipe", category="procedural", importance=5)
    hits = memory.retrieve("database migration", limit=3)
    assert hits and "migration" in hits[0]["content"]
    assert len(hits) <= 3
    by_cat = memory.retrieve("migration", limit=10, category="procedural")
    assert all(r["category"] == "procedural" for r in by_cat)


def test_work_history_roundtrip(tmp_path):
    memory = ProjectMemory(tmp_path)
    entry_id = memory.record_work_history({
        "session_id": "s1", "task_id": "T-1", "agent_id": "backend_engineer",
        "objective": "fix failing test", "outcome": "PARTIALLY_VERIFIED",
        "overall_status": "PASS", "tool_usage": [{"tool": "workspace_read"}],
        "evidence": [{"tool": "run_command", "result": "1 passed"}],
        "files_changed": ["src/x.py"], "duration_s": 12.5,
    })
    rows = memory.work_history(agent_id="backend_engineer")
    assert rows and rows[0]["id"] == entry_id
    assert rows[0]["outcome"] == "PARTIALLY_VERIFIED"
    assert json.loads(rows[0]["files_changed"]) == ["src/x.py"]


def test_model_call_ledger(tmp_path):
    memory = ProjectMemory(tmp_path)
    memory.record_model_call("m1", purpose="plan", tokens_in=100, tokens_out=50,
                             latency_s=1.2, usage_estimated=False)
    memory.record_model_call("m1", purpose="task", usage_estimated=True)
    summary = memory.model_usage_summary()
    assert summary and summary[0]["model"] == "m1"
    assert summary[0]["calls"] == 2
    assert summary[0]["estimated_calls"] == 1


def test_store_integrity_and_backup(tmp_path):
    memory = ProjectMemory(tmp_path)
    memory.remember("check integrity")
    assert memory.store.integrity_check() == "ok"
    backup_path = tmp_path / "backup.db"
    memory.store.backup(backup_path)
    restored = SQLiteStore(backup_path)
    rows = restored.execute("SELECT COUNT(*) c FROM memories")
    assert rows[0]["c"] >= 1
    restored.close()
