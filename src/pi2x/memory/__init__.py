"""Durable, local project memory and resumable workflow checkpoints.

SQLite-backed (WAL + FTS5). The public API (remember/retrieve/checkpoint/
resume/records) is preserved from the JSONL journal; the JSONL journal is
migrated automatically on first use and kept as a read-only backup.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .agent_memory import AgentMemory
from .knowledge import KnowledgeGraph
from .migrate import migrate_jsonl_to_sqlite
from .models import MEMORY_CATEGORIES, MEMORY_STATUSES, WORK_OUTCOMES
from .project_profile import discover_project_profile, project_profile_signature
from .retrieval import (
    FTS5Retriever,
    HybridRetriever,
    configured_embedding_provider,
)
from .store import SQLiteStore, now

_LOGGER = logging.getLogger(__name__)

__all__ = [
    "MEMORY_CATEGORIES",
    "WORK_OUTCOMES",
    "AgentMemory",
    "FTS5Retriever",
    "KnowledgeGraph",
    "ProjectMemory",
    "SQLiteStore",
    "migrate_jsonl_to_sqlite",
]


class ProjectMemory:
    """Persistent memory with importance-ranked retrieval.

    Memory is project-local, transparent, and editable. It stores no model
    hidden state; it stores explicit notes, decisions, facts, evidence, and
    structured work history in SQLite.
    """

    def __init__(self, workspace_root: str | Path, semantic_embedder=None):
        self.root = Path(workspace_root).resolve()
        self.state_dir = self.root / ".pi2x"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.journal = self.state_dir / "memory.jsonl"
        self.checkpoint_dir = self.state_dir / "sessions"
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.store = SQLiteStore(self.state_dir / "memory.db")
        shared_path = os.getenv("PI2X_GLOBAL_MEMORY_PATH", "").strip()
        self.shared_memory_path = (
            Path(shared_path).expanduser().resolve() if shared_path else None
        )
        self._shared_store: SQLiteStore | None = None
        self._shared_retriever = None
        self.lexical_retriever = FTS5Retriever(self.store)
        self.semantic_embedder = semantic_embedder or configured_embedding_provider()
        self.retriever = (
            HybridRetriever(self.store, self.lexical_retriever, self.semantic_embedder)
            if self.semantic_embedder is not None else self.lexical_retriever
        )
        self.knowledge = KnowledgeGraph(self.store)
        self._agent_memory: AgentMemory | None = None
        self._closed = False
        migrated = migrate_jsonl_to_sqlite(self.journal, self.store)
        if migrated.get("migrated"):
            self.remember(
                f"Migrated {migrated['migrated']} notes from legacy JSONL journal",
                category="evolution", importance=2, tags=["migration"],
                source="memory-engine",
            )

    @property
    def agent_memory(self) -> AgentMemory:
        if self._agent_memory is None:
            self._agent_memory = AgentMemory(self)
        return self._agent_memory

    def close(self) -> None:
        if not self._closed:
            self.store.close()
            if self._shared_store is not None and self._shared_store is not self.store:
                self._shared_store.close()
            self._closed = True

    def _get_shared_store(self) -> SQLiteStore | None:
        if self.shared_memory_path is None:
            return None
        if self.shared_memory_path == self.store.db_path.resolve():
            return self.store
        if self._shared_store is None:
            self._shared_store = SQLiteStore(self.shared_memory_path)
        return self._shared_store

    def _get_shared_retriever(self):
        store = self._get_shared_store()
        if store is None:
            return None
        if self._shared_retriever is None:
            lexical = FTS5Retriever(store)
            self._shared_retriever = (
                HybridRetriever(store, lexical, self.semantic_embedder)
                if self.semantic_embedder is not None else lexical
            )
        return self._shared_retriever

    def publish_to_global_memory(self, record, task_id: str = "") -> str | None:
        store = self._get_shared_store()
        if store is None:
            return None
        source_key = hashlib.sha256(
            f"{self.root}\0{record.id}".encode()
        ).hexdigest()
        global_id = f"shared-{source_key}"
        content_hash = hashlib.sha256(
            f"{self.root}\0{record.content}".encode()
        ).hexdigest()
        published_at = now()
        existing = store.execute(
            "SELECT id FROM memories WHERE id=?", (global_id,)
        )
        if existing:
            store.execute_write(
                """UPDATE memories SET visibility='shared', status='verified',
                   published_from_task=?, published_at=?, updated_at=? WHERE id=?""",
                (task_id[:120], published_at, published_at, global_id),
            )
        else:
            store.execute_write(
                """INSERT INTO memories
                   (id, category, status, importance, tags, source, agent_id,
                    project, content, content_hash, version, superseded_by,
                    created_at, updated_at, visibility, published_from_task, published_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    global_id, record.category, "verified", record.importance,
                    json.dumps(record.tags, ensure_ascii=False), record.source,
                    record.agent_id, record.project or self.root.name, record.content,
                    content_hash, record.version, record.superseded_by,
                    record.created_at, published_at, "shared", task_id[:120], published_at,
                ),
            )
        if isinstance(self._get_shared_retriever(), HybridRetriever):
            self._shared_retriever.index_record(global_id, record.content)
        return global_id

    def unpublish_global_memory(self, memory_id: str) -> None:
        store = self._get_shared_store()
        if store is None:
            return
        source_key = hashlib.sha256(
            f"{self.root}\0{memory_id}".encode()
        ).hexdigest()
        global_id = f"shared-{source_key}"
        store.execute_write(
            "UPDATE memories SET visibility='private', updated_at=? WHERE id=?",
            (now(), global_id),
        )

    def retrieve_global_shared(self, query: str, limit: int = 8):
        retriever = self._get_shared_retriever()
        if retriever is None:
            return []
        return retriever.retrieve(
            query, limit=limit, visibility="shared", status="verified"
        )

    def reindex_semantic(self, limit: int = 5000) -> int:
        if self.semantic_embedder is None:
            raise RuntimeError(
                "Configure PI2X_EMBEDDING_MODEL and a loopback Ollama endpoint "
                "before reindexing semantic memory."
            )
        return self.retriever.reindex(limit)

    def _index_semantic(self, memory_id: str, content: str) -> None:
        if isinstance(self.retriever, HybridRetriever):
            try:
                self.retriever.index_record(memory_id, content)
            except Exception:
                _LOGGER.exception("Failed to index memory embedding %s", memory_id)

    # -- notes -----------------------------------------------------------

    def _safe(self, text: str, limit=5000) -> str:
        text = str(text).strip()
        text = re.sub(
            r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+",
            r"\1=[REDACTED]", text,
        )
        text = re.sub(
            r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{12,}|"
            r"github_pat_[A-Za-z0-9_]{12,})",
            "[REDACTED_TOKEN]", text,
        )
        return text[:limit]

    def remember(
        self,
        content: str,
        category="note",
        importance=3,
        tags=None,
        source="agent",
        agent_id: str | None = None,
        status: str = "active",
    ) -> dict:
        content = self._safe(content)
        if not content:
            raise ValueError("Memory content cannot be empty")
        if category not in MEMORY_CATEGORIES:
            category = "note"
        if status not in ("active", "verified", "unverified", "assumption"):
            status = "active"
        importance = max(1, min(5, int(importance)))
        now_ts = now()
        record = {
            "id": hashlib.sha256(
                f"{time.time_ns()}:{content}".encode()
            ).hexdigest()[:16],
            "timestamp": now_ts,
            "category": category,
            "importance": importance,
            "tags": [self._safe(x, 80) for x in (tags or [])[:20]],
            "source": self._safe(source, 100),
            "agent_id": agent_id,
            "status": status,
            "content": content,
        }
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        try:
            self.store.execute_write(
                """INSERT INTO memories
                   (id, category, status, importance, tags, source, agent_id,
                    project, content, content_hash, version, superseded_by,
                    created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    record["id"], record["category"], record["status"],
                    record["importance"],
                    json.dumps(record["tags"], ensure_ascii=False),
                    record["source"], record["agent_id"],
                    self.root.name, content,
                    content_hash,
                    1, None, now_ts, now_ts,
                ),
            )
        except sqlite3.IntegrityError:
            rows = self.store.execute(
                """SELECT id, category, status, importance, tags, source,
                          agent_id, content, created_at
                   FROM memories WHERE content_hash=?""",
                (content_hash,),
            )
            if not rows:
                raise
            existing = rows[0]
            self._index_semantic(existing["id"], existing["content"])
            return {
                "id": existing["id"],
                "timestamp": existing["created_at"],
                "category": existing["category"],
                "importance": int(existing["importance"]),
                "tags": json.loads(existing["tags"]),
                "source": existing["source"],
                "agent_id": existing["agent_id"],
                "status": existing["status"],
                "content": existing["content"],
            }
        self._index_semantic(record["id"], content)
        return record

    def records(self, limit: int = 1000) -> list[dict]:
        return [asdict(r) for r in self.retriever.list_records(limit=limit)]

    def retrieve(self, query: str, limit=8, category=None, status=None) -> list[dict]:
        rows = self.retriever.retrieve(
            query, limit=limit, category=category, status=status
        )
        return [asdict(r) for r in rows]

    def update_memory(
        self, memory_id: str, *, content: str | None = None,
        category: str | None = None, status: str | None = None,
        importance: int | None = None, tags: list[str] | None = None,
    ) -> dict:
        record = self.retriever.get_by_id(memory_id)
        if record is None:
            raise KeyError(f"Memory not found: {memory_id}")
        values = {
            "content": self._safe(content) if content is not None else record.content,
            "category": category if category is not None else record.category,
            "status": status if status is not None else record.status,
            "importance": max(1, min(5, int(importance))) if importance is not None else record.importance,
            "tags": [self._safe(tag, 80) for tag in tags[:20]] if tags is not None else record.tags,
        }
        if not values["content"]:
            raise ValueError("Memory content cannot be empty")
        if values["category"] not in MEMORY_CATEGORIES:
            raise ValueError(f"Unknown memory category: {values['category']}")
        if values["status"] not in MEMORY_STATUSES:
            raise ValueError(f"Unknown memory status: {values['status']}")
        content_hash = hashlib.sha256(values["content"].encode()).hexdigest()
        try:
            self.store.execute_write(
                """UPDATE memories SET content=?, content_hash=?, category=?, status=?,
                   importance=?, tags=?, updated_at=? WHERE id=?""",
                (
                    values["content"], content_hash, values["category"],
                    values["status"], values["importance"],
                    json.dumps(values["tags"], ensure_ascii=False), now(), memory_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Another memory already has the same content") from exc
        updated = self.retriever.get_by_id(memory_id)
        if updated is None:
            raise KeyError(f"Memory not found after update: {memory_id}")
        self._index_semantic(memory_id, values["content"])
        return asdict(updated)

    def clear_memories(self) -> int:
        """Clear notes/knowledge while preserving sessions and work history."""
        return self.store.clear_memories()

    def refresh_project_profile(self, workspace) -> dict:
        signature = project_profile_signature(workspace)
        profile_id = self.store.get_meta("project_profile_memory_id")
        if signature == self.store.get_meta("project_profile_signature") and profile_id:
            existing = self.retriever.get_by_id(profile_id)
            if existing is not None:
                try:
                    profile = json.loads(existing.content)
                except json.JSONDecodeError:
                    pass
                else:
                    return {
                        "profile": profile,
                        "memory_id": existing.id,
                        "updated": False,
                    }
        profile = discover_project_profile(workspace)
        content = json.dumps(profile, indent=2, ensure_ascii=False)
        if profile_id:
            try:
                record = self.update_memory(
                    profile_id, content=content, category="semantic", status="verified",
                    importance=4, tags=["project-profile", profile["project"]],
                )
                self.store.set_meta("project_profile_signature", signature)
                return {"profile": profile, "memory_id": record["id"], "updated": True}
            except KeyError:
                pass
        record = self.remember(
            content, category="semantic", importance=4,
            tags=["project-profile", profile["project"]],
            source="project-scanner", status="verified",
        )
        self.store.set_meta("project_profile_memory_id", record["id"])
        self.store.set_meta("project_profile_signature", signature)
        return {"profile": profile, "memory_id": record["id"], "updated": False}

    # -- work history (Experience Engine data layer) ----------------------

    def record_work_history(self, entry: dict[str, Any]) -> str:
        entry_id = entry.get("id") or hashlib.sha256(
            f"wh:{time.time_ns()}:{entry.get('task_id','')}".encode()
        ).hexdigest()[:16]
        outcome = entry.get("outcome", "NOT_VERIFIED")
        if outcome not in WORK_OUTCOMES:
            outcome = "NOT_VERIFIED"
        self.store.execute_write(
            """INSERT OR REPLACE INTO work_history
               (id, session_id, task_id, agent_id, requirement_ids, objective,
                outcome, overall_status, tool_usage, evidence, errors, lessons,
                files_changed, project_id, initial_findings, decisions,
                successful_approaches, failed_approaches,
                duration_s, model, tokens_in, tokens_out,
                cost_usd, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                entry_id,
                str(entry.get("session_id", "")),
                str(entry.get("task_id", "")),
                str(entry.get("agent_id", "")),
                json.dumps(entry.get("requirement_ids", []), ensure_ascii=False),
                self._safe(entry.get("objective", ""), 2000),
                outcome,
                str(entry.get("overall_status", "")),
                json.dumps(entry.get("tool_usage", []), ensure_ascii=False)[:60000],
                json.dumps(entry.get("evidence", []), ensure_ascii=False)[:60000],
                self._safe(entry.get("errors", ""), 2000),
                self._safe(entry.get("lessons", ""), 2000),
                json.dumps(entry.get("files_changed", []), ensure_ascii=False),
                str(entry.get("project_id", "")),
                self._safe(entry.get("initial_findings", ""), 2000),
                self._safe(entry.get("decisions", ""), 2000),
                self._safe(entry.get("successful_approaches", ""), 2000),
                self._safe(entry.get("failed_approaches", ""), 2000),
                float(entry.get("duration_s", 0) or 0),
                str(entry.get("model", "")),
                int(entry.get("tokens_in", 0) or 0),
                int(entry.get("tokens_out", 0) or 0),
                float(entry.get("cost_usd", 0) or 0),
                float(entry.get("created_at", now()) or now()),
            ),
        )
        return entry_id

    def work_history(
        self, agent_id: str | None = None, session_id: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        sql = "SELECT * FROM work_history"
        conditions, params = [], []
        if agent_id:
            conditions.append("agent_id=?")
            params.append(agent_id)
        if session_id:
            conditions.append("session_id=?")
            params.append(session_id)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(max(1, min(int(limit), 500)))
        return [dict(row) for row in self.store.execute(sql, tuple(params))]

    def record_model_call(
        self, model: str, purpose: str = "", session_id: str | None = None,
        tokens_in: int = 0, tokens_out: int = 0, latency_s: float = 0.0,
        cost_usd: float = 0.0, usage_estimated: bool = False,
        delegate: str = "",
    ) -> str:
        call_id = uuid.uuid4().hex[:16]
        self.store.execute_write(
            """INSERT INTO model_calls
               (id, ts, model, purpose, session_id, tokens_in, tokens_out,
                latency_s, cost_usd, usage_estimated, delegate)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                call_id, now(), str(model)[:120], str(purpose)[:80],
                session_id, int(tokens_in or 0), int(tokens_out or 0),
                float(latency_s or 0), float(cost_usd or 0),
                1 if usage_estimated else 0, str(delegate)[:80],
            ),
        )
        return call_id

    def model_usage_summary(self) -> list[dict[str, Any]]:
        rows = self.store.execute(
            """SELECT model, delegate, COUNT(*) calls, SUM(tokens_in) tin,
                      SUM(tokens_out) tout, SUM(cost_usd) cost,
                      AVG(latency_s) latency,
                      SUM(usage_estimated) estimated_calls
               FROM model_calls GROUP BY model, delegate ORDER BY calls DESC"""
        )
        return [dict(row) for row in rows]

    # -- checkpoints -------------------------------------------------------

    def checkpoint(self, session_id: str, payload: dict[str, Any]) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session_id):
            raise ValueError("Invalid session id")
        path = self.checkpoint_dir / f"{session_id}.json"
        safe_payload = json.loads(json.dumps(payload, default=str))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"updated_at": time.time(), "payload": safe_payload},
                indent=2, ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        os.replace(tmp, path)
        return path

    def resume(self, session_id: str) -> dict | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session_id):
            raise ValueError("Invalid session id")
        path = self.checkpoint_dir / f"{session_id}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8")).get("payload")
