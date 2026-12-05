"""Memory persistence: restarts, archival, reactivation, backup recovery (ACs 4, 8, 9, 12)."""
import sqlite3
from pathlib import Path

import pytest

from pi2x.lifecycle import AgentLifecycleManager
from pi2x.memory import ProjectMemory
from pi2x.registry import AgentRegistry

AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"


@pytest.fixture
def workspace(tmp_path):
    return tmp_path


def _seed(memory):
    memory.agent_memory.remember_agent(
        "backend_engineer", "durable lesson: connection pooling beats reconnect",
        category="procedural", status="verified",
    )


# AC4: memories survive application restarts
def test_memories_survive_restart(workspace):
    first = ProjectMemory(workspace)
    _seed(first)
    # Simulate restart: a completely new facade over the same DB file.
    second = ProjectMemory(workspace)
    hits = second.agent_memory.retrieve_for_agent(
        "backend_engineer", "connection pooling"
    )
    assert hits and "connection pooling" in hits[0]["content"]


# AC8: archived agents retain their memory
def test_archived_agent_retains_memory(workspace):
    memory = ProjectMemory(workspace)
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic({
        "name": "Archive Test Specialist", "specialization": "archive testing domain",
        "description": "Archive test.", "system_instructions": "Own archive tests.",
        "capability_profile": ["archive"], "evaluation_criteria": ["works"],
    }, actor="test")
    memory.agent_memory.remember_agent(
        agent["id"], "pre-archive knowledge", category="semantic",
    )
    manager.archive(agent["id"], reason="assignment complete")
    # Memory rows untouched
    stats = memory.agent_memory.memory_stats(agent["id"])
    assert stats["total"] == 1
    hits = memory.agent_memory.retrieve_for_agent(agent["id"], "pre-archive knowledge")
    assert hits


# AC9: reactivated agents recover their experience
def test_reactivated_agent_recovers_experience(workspace):
    memory = ProjectMemory(workspace)
    manager = AgentLifecycleManager(memory)
    manager.ensure_permanent_roster(AgentRegistry(AGENTS_DIR))
    agent = manager.create_dynamic({
        "name": "Reactivate Specialist", "specialization": "reactivation testing",
        "description": "Reactivate test.", "system_instructions": "Own reactivation.",
        "capability_profile": ["reactivation"], "evaluation_criteria": ["works"],
    }, actor="test")
    memory.agent_memory.remember_agent(
        agent["id"], "technique learned before archival", category="procedural",
        status="verified",
    )
    memory.record_work_history({
        "session_id": "s1", "task_id": "T-1", "agent_id": agent["id"],
        "objective": "prior task", "outcome": "PARTIALLY_VERIFIED",
    })
    manager.archive(agent["id"], reason="done")
    manager.reactivate(agent["id"], actor="test")
    hits = memory.agent_memory.retrieve_for_agent(agent["id"], "technique learned")
    assert hits and "before archival" in hits[0]["content"]
    history = memory.work_history(agent_id=agent["id"])
    assert history and history[0]["task_id"] == "T-1"


# AC12: backup and corruption recovery
def test_backup_restore_recovers_data(workspace, tmp_path):
    memory = ProjectMemory(workspace)
    _seed(memory)
    backup_path = tmp_path / "backup.db"
    memory.agent_memory.backup(backup_path)
    # Corrupt the original
    (workspace / ".pi2x" / "memory.db").write_bytes(b"corrupted garbage")
    # Restoring from backup: copy it over and verify
    restored_db = tmp_path / "restored" / ".pi2x" / "memory.db"
    restored_db.parent.mkdir(parents=True, exist_ok=True)
    restored_db.write_bytes(backup_path.read_bytes())
    restored = ProjectMemory(restored_db.parent.parent)
    assert restored.store.integrity_check() == "ok"
    hits = restored.agent_memory.retrieve_for_agent(
        "backend_engineer", "connection pooling"
    )
    assert hits and "connection pooling" in hits[0]["content"]


def test_backup_default_location_is_timestamped(workspace):
    memory = ProjectMemory(workspace)
    _seed(memory)
    path = memory.agent_memory.backup()
    assert path.exists()
    assert path.parent == memory.state_dir / "backups"
    assert path.name.startswith("memory-")


# Schema migration: pre-existing v1 DB without new columns
def test_schema_migration_upgrades_v1_database(workspace):
    db_path = workspace / ".pi2x" / "memory.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Hand-build a v1-era DB: memories without visibility columns.
    conn = sqlite3.connect(str(db_path))
    conn.executescript("""
        CREATE TABLE memories (
          id TEXT PRIMARY KEY, category TEXT, status TEXT, importance INTEGER,
          tags TEXT, source TEXT, agent_id TEXT, project TEXT, content TEXT,
          content_hash TEXT UNIQUE, version INTEGER, superseded_by TEXT,
          created_at REAL, updated_at REAL
        );
        CREATE TABLE work_history (
          id TEXT PRIMARY KEY, session_id TEXT, task_id TEXT, agent_id TEXT,
          requirement_ids TEXT, objective TEXT, outcome TEXT, overall_status TEXT,
          tool_usage TEXT, evidence TEXT, errors TEXT, lessons TEXT,
          files_changed TEXT, duration_s REAL, model TEXT, tokens_in INTEGER,
          tokens_out INTEGER, cost_usd REAL, created_at REAL
        );
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO memories VALUES ('m1','note','active',3,'[]','agent',NULL,NULL,
          'legacy row content','hash1',1,NULL,1.0,1.0);
        INSERT INTO work_history VALUES ('w1','s','t','a','[]','obj','NOT_VERIFIED','',
          '[]','[]','','','[]',0,'',0,0,0,1.0);
        INSERT INTO meta VALUES ('schema_version','1');
    """)
    conn.commit()
    conn.close()
    # Reopen via the store: columns must be added in place, data intact.
    memory = ProjectMemory(workspace)
    row = memory.store.execute("SELECT * FROM memories WHERE id='m1'")[0]
    assert row["visibility"] == "private"
    wh = memory.store.execute("SELECT * FROM work_history WHERE id='w1'")[0]
    assert wh["project_id"] == ""
    assert memory.store.integrity_check() == "ok"
    assert memory.store.get_meta("schema_version") == "4"
