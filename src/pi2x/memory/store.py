"""SQLite storage for persistent memory, work history, and evolution state."""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

SCHEMA_VERSION = 4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY,
  category TEXT NOT NULL DEFAULT 'note'
    CHECK(category IN ('identity','episodic','semantic','procedural',
                       'failure','evolution','workflow','note')),
  status TEXT NOT NULL DEFAULT 'active'
    CHECK(status IN ('active','verified','unverified','assumption',
                     'historical','outdated','archived')),
  importance INTEGER NOT NULL DEFAULT 3,
  tags TEXT NOT NULL DEFAULT '[]',
  source TEXT NOT NULL DEFAULT 'agent',
  agent_id TEXT,
  project TEXT,
  content TEXT NOT NULL,
  content_hash TEXT NOT NULL UNIQUE,
  version INTEGER NOT NULL DEFAULT 1,
  superseded_by TEXT,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
  content, tags, category, content='memories', content_rowid='rowid'
);
CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
  INSERT INTO memories_fts(rowid, content, tags, category)
  VALUES (new.rowid, new.content, new.tags, new.category);
END;
CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content, tags, category)
  VALUES ('delete', old.rowid, old.content, old.tags, old.category);
END;
CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
  INSERT INTO memories_fts(memories_fts, rowid, content, tags, category)
  VALUES ('delete', old.rowid, old.content, old.tags, old.category);
  INSERT INTO memories_fts(rowid, content, tags, category)
  VALUES (new.rowid, new.content, new.tags, new.category);
END;

CREATE TABLE IF NOT EXISTS memory_embeddings (
  memory_id TEXT PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
  model_id TEXT NOT NULL,
  vector TEXT NOT NULL,
  updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_embeddings_model
  ON memory_embeddings(model_id, updated_at);

CREATE TABLE IF NOT EXISTS knowledge_edges (
  id TEXT PRIMARY KEY,
  subject_id TEXT NOT NULL REFERENCES memories(id),
  predicate TEXT NOT NULL,
  object_id TEXT NOT NULL REFERENCES memories(id),
  confidence REAL NOT NULL DEFAULT 1.0,
  provenance TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_edges_subject ON knowledge_edges(subject_id);
CREATE INDEX IF NOT EXISTS idx_edges_object ON knowledge_edges(object_id);

CREATE TABLE IF NOT EXISTS work_history (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  task_id TEXT NOT NULL,
  agent_id TEXT NOT NULL,
  requirement_ids TEXT NOT NULL DEFAULT '[]',
  objective TEXT NOT NULL,
  outcome TEXT NOT NULL DEFAULT 'NOT_VERIFIED'
    CHECK(outcome IN ('VERIFIED','PARTIALLY_VERIFIED','FAILED','INTERRUPTED','NOT_VERIFIED')),
  overall_status TEXT NOT NULL DEFAULT '',
  tool_usage TEXT NOT NULL DEFAULT '[]',
  evidence TEXT NOT NULL DEFAULT '[]',
  errors TEXT NOT NULL DEFAULT '',
  lessons TEXT NOT NULL DEFAULT '',
  files_changed TEXT NOT NULL DEFAULT '[]',
  duration_s REAL NOT NULL DEFAULT 0,
  model TEXT NOT NULL DEFAULT '',
  tokens_in INTEGER NOT NULL DEFAULT 0,
  tokens_out INTEGER NOT NULL DEFAULT 0,
  cost_usd REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_agent ON work_history(agent_id, created_at);
CREATE INDEX IF NOT EXISTS idx_history_session ON work_history(session_id);

CREATE TABLE IF NOT EXISTS agent_metrics (
  agent_id TEXT NOT NULL,
  window_start REAL NOT NULL,
  tasks_total INTEGER NOT NULL DEFAULT 0,
  tasks_pass INTEGER NOT NULL DEFAULT 0,
  recovery_used INTEGER NOT NULL DEFAULT 0,
  tool_errors INTEGER NOT NULL DEFAULT 0,
  avg_tool_calls REAL NOT NULL DEFAULT 0,
  avg_duration_s REAL NOT NULL DEFAULT 0,
  tokens_total INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (agent_id, window_start)
);

CREATE TABLE IF NOT EXISTS model_calls (
  id TEXT PRIMARY KEY,
  ts REAL NOT NULL,
  model TEXT NOT NULL,
  purpose TEXT NOT NULL DEFAULT '',
  session_id TEXT,
  tokens_in INTEGER NOT NULL DEFAULT 0,
  tokens_out INTEGER NOT NULL DEFAULT 0,
  latency_s REAL NOT NULL DEFAULT 0,
  cost_usd REAL NOT NULL DEFAULT 0,
  usage_estimated INTEGER NOT NULL DEFAULT 0,
  delegate TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_calls_model ON model_calls(model, ts);

CREATE TABLE IF NOT EXISTS proposals (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  target TEXT NOT NULL DEFAULT '',
  objective TEXT NOT NULL,
  baseline_ref TEXT NOT NULL DEFAULT '',
  experiment_ref TEXT NOT NULL DEFAULT '',
  result_ref TEXT NOT NULL DEFAULT '',
  rollback_ref TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT 'draft'
    CHECK(state IN ('draft','experimenting','evaluated','review',
                    'promoted','rejected','rolled_back')),
  evidence TEXT NOT NULL DEFAULT '[]',
  created_at REAL NOT NULL,
  decided_at REAL
);

CREATE TABLE IF NOT EXISTS config_versions (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK(kind IN ('agent_prompt','config','roster')),
  key TEXT NOT NULL,
  payload TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  created_at REAL NOT NULL,
  promoted_from TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS experiments (
  id TEXT PRIMARY KEY,
  proposal_id TEXT NOT NULL REFERENCES proposals(id),
  workspace_path TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'running',
  started_at REAL NOT NULL,
  finished_at REAL,
  benchmark_results TEXT NOT NULL DEFAULT '[]',
  cleanup_at REAL
);

CREATE TABLE IF NOT EXISTS benchmarks (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  case_count INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL,
  UNIQUE(name, version)
);

CREATE TABLE IF NOT EXISTS benchmark_runs (
  id TEXT PRIMARY KEY,
  benchmark_id TEXT NOT NULL REFERENCES benchmarks(id),
  config_version TEXT NOT NULL DEFAULT '',
  scores TEXT NOT NULL DEFAULT '{}',
  overall REAL NOT NULL DEFAULT 0,
  passed INTEGER NOT NULL DEFAULT 0,
  vs_baseline_delta REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_registry (
  id TEXT PRIMARY KEY,
  mur_id TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  agent_class TEXT NOT NULL
    CHECK(agent_class IN ('base','additional','extension','dynamic')),
  origin TEXT NOT NULL DEFAULT 'permanent'
    CHECK(origin IN ('permanent','dynamic')),
  specialization TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  system_instructions TEXT NOT NULL DEFAULT '',
  capability_profile TEXT NOT NULL DEFAULT '[]',
  tool_permissions TEXT NOT NULL DEFAULT '[]',
  model_preferences TEXT NOT NULL DEFAULT '{}',
  memory_refs TEXT NOT NULL DEFAULT '[]',
  evaluation_criteria TEXT NOT NULL DEFAULT '[]',
  version INTEGER NOT NULL DEFAULT 1,
  config_version_id TEXT NOT NULL DEFAULT '',
  lifecycle_state TEXT NOT NULL DEFAULT 'AVAILABLE'
    CHECK(lifecycle_state IN ('AVAILABLE','ACTIVE','BUSY','PAUSED','EVALUATING',
                              'ARCHIVED','REACTIVATING','DISABLED','FAILED')),
  created_by TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS agent_registry_fts USING fts5(
  name, specialization, description, capability_profile,
  content='agent_registry', content_rowid='rowid'
);
CREATE TRIGGER IF NOT EXISTS agent_registry_ai AFTER INSERT ON agent_registry BEGIN
  INSERT INTO agent_registry_fts(rowid, name, specialization, description, capability_profile)
  VALUES (new.rowid, new.name, new.specialization, new.description, new.capability_profile);
END;
CREATE TRIGGER IF NOT EXISTS agent_registry_ad AFTER DELETE ON agent_registry BEGIN
  INSERT INTO agent_registry_fts(agent_registry_fts, rowid, name, specialization, description, capability_profile)
  VALUES ('delete', old.rowid, old.name, old.specialization, old.description, old.capability_profile);
END;
CREATE TRIGGER IF NOT EXISTS agent_registry_au AFTER UPDATE ON agent_registry BEGIN
  INSERT INTO agent_registry_fts(agent_registry_fts, rowid, name, specialization, description, capability_profile)
  VALUES ('delete', old.rowid, old.name, old.specialization, old.description, old.capability_profile);
  INSERT INTO agent_registry_fts(rowid, name, specialization, description, capability_profile)
  VALUES (new.rowid, new.name, new.specialization, new.description, new.capability_profile);
END;
CREATE INDEX IF NOT EXISTS idx_agent_registry_state
  ON agent_registry(lifecycle_state);

CREATE TABLE IF NOT EXISTS agent_lifecycle (
  id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL,
  mur_id TEXT NOT NULL DEFAULT '',
  action TEXT NOT NULL CHECK(action IN ('register','state_change','assign',
    'release','modify','archive','reactivate','version_bump','validation_error')),
  from_state TEXT NOT NULL DEFAULT '',
  to_state TEXT NOT NULL DEFAULT '',
  actor TEXT NOT NULL DEFAULT '',
  task_id TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '{}',
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lifecycle_agent
  ON agent_lifecycle(agent_id, created_at);

CREATE TABLE IF NOT EXISTS agent_assignments (
  id TEXT PRIMARY KEY,
  agent_id TEXT NOT NULL,
  task_id TEXT NOT NULL,
  session_id TEXT NOT NULL DEFAULT '',
  objective TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT 'assigned'
    CHECK(state IN ('assigned','running','completed','failed','released')),
  assigned_by TEXT NOT NULL DEFAULT '',
  validated INTEGER NOT NULL DEFAULT 0,
  outcome TEXT NOT NULL DEFAULT '',
  created_at REAL NOT NULL,
  finished_at REAL
);
CREATE INDEX IF NOT EXISTS idx_assign_agent
  ON agent_assignments(agent_id, created_at);

CREATE TABLE IF NOT EXISTS memory_feedback (
  id TEXT PRIMARY KEY,
  memory_id TEXT NOT NULL,
  agent_id TEXT NOT NULL,
  task_id TEXT NOT NULL DEFAULT '',
  used INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_memory ON memory_feedback(memory_id);
CREATE INDEX IF NOT EXISTS idx_feedback_agent ON memory_feedback(agent_id);
"""


class SQLiteStore:
    """Thread-safe SQLite access. One connection, serialized by a lock.

    The workflow engine runs provider calls via asyncio.to_thread, so all
    access is guarded; keep transactions short.
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(
            str(self.db_path), check_same_thread=False, timeout=30
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._ensure_columns()
            self._conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self._conn.execute(
                "UPDATE meta SET value=? WHERE key='schema_version'",
                (str(SCHEMA_VERSION),),
            )
            self._conn.commit()

    def _ensure_columns(self) -> None:
        """Add columns introduced after v1 to pre-existing databases.

        CREATE TABLE IF NOT EXISTS cannot alter existing tables, so each
        new column is checked against PRAGMA table_info before ALTER.
        """
        def _add(table: str, column: str, ddl: str) -> None:
            cols = {
                row[1] for row in self._conn.execute(f"PRAGMA table_info({table})")
            }
            if column not in cols:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")

        _add(
            "memories", "visibility",
            "visibility TEXT NOT NULL DEFAULT 'private' "
            "CHECK(visibility IN ('private','shared'))",
        )
        _add("memories", "published_from_task",
             "published_from_task TEXT NOT NULL DEFAULT ''")
        _add("memories", "published_at", "published_at REAL")
        _add("work_history", "project_id", "project_id TEXT NOT NULL DEFAULT ''")
        _add("work_history", "initial_findings",
             "initial_findings TEXT NOT NULL DEFAULT ''")
        _add("work_history", "decisions", "decisions TEXT NOT NULL DEFAULT ''")
        _add("work_history", "successful_approaches",
             "successful_approaches TEXT NOT NULL DEFAULT ''")
        _add("work_history", "failed_approaches",
             "failed_approaches TEXT NOT NULL DEFAULT ''")
        _add("model_calls", "delegate",
             "delegate TEXT NOT NULL DEFAULT ''")

    def execute(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            self._conn.commit()
            return rows

    def execute_write(self, sql: str, params: tuple = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.rowcount

    def executemany_write(self, sql: str, seq: list[tuple]) -> None:
        with self._lock:
            self._conn.executemany(sql, seq)
            self._conn.commit()

    def clear_memories(self) -> int:
      """Delete memory notes and their relations without deleting history."""
      with self._lock:
        try:
          self._conn.execute("BEGIN IMMEDIATE")
          count = self._conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
          self._conn.execute("DELETE FROM knowledge_edges")
          self._conn.execute("DELETE FROM memory_feedback")
          self._conn.execute("DELETE FROM memories")
          self._conn.commit()
          return int(count)
        except Exception:
          self._conn.rollback()
          raise

    def get_meta(self, key: str) -> str | None:
        rows = self.execute("SELECT value FROM meta WHERE key=?", (key,))
        return rows[0]["value"] if rows else None

    def set_meta(self, key: str, value: str) -> None:
        self.execute_write(
            "INSERT INTO meta(key, value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def integrity_check(self) -> str:
        rows = self.execute("PRAGMA integrity_check")
        return rows[0][0] if rows else "unknown"

    def backup(self, target_path: Path) -> None:
        with self._lock:
            target = sqlite3.connect(str(target_path))
            try:
                self._conn.backup(target)
            finally:
                target.close()

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def now() -> float:
    return time.time()
