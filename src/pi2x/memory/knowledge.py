"""Relational knowledge, dedup, consolidation, and archival over the store."""
from __future__ import annotations

import hashlib
import json
import time

from .models import KnowledgeEdge, MemoryRecord
from .store import SQLiteStore, now


class KnowledgeGraph:
    def __init__(self, store: SQLiteStore):
        self.store = store

    def add_edge(
        self,
        subject_id: str,
        predicate: str,
        object_id: str,
        confidence: float = 1.0,
        provenance: str = "",
    ) -> KnowledgeEdge:
        edge_id = hashlib.sha256(
            f"{subject_id}:{predicate}:{object_id}:{time.time_ns()}".encode()
        ).hexdigest()[:16]
        edge = KnowledgeEdge(
            id=edge_id,
            subject_id=subject_id,
            predicate=predicate,
            object_id=object_id,
            confidence=max(0.0, min(1.0, float(confidence))),
            provenance=provenance[:200],
            created_at=now(),
        )
        self.store.execute_write(
            """INSERT INTO knowledge_edges
               (id, subject_id, predicate, object_id, confidence, provenance, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                edge.id, edge.subject_id, edge.predicate, edge.object_id,
                edge.confidence, edge.provenance, edge.created_at,
            ),
        )
        return edge

    def edges_for(self, memory_id: str) -> list[dict]:
        rows = self.store.execute(
            """SELECT * FROM knowledge_edges
               WHERE subject_id=? OR object_id=?""",
            (memory_id, memory_id),
        )
        return [dict(row) for row in rows]

    def find_duplicates(self) -> list[list[str]]:
        """Group memory IDs sharing identical content hashes."""
        rows = self.store.execute(
            """SELECT content_hash, GROUP_CONCAT(id) AS ids
               FROM memories WHERE status != 'archived'
               GROUP BY content_hash HAVING COUNT(*) > 1"""
        )
        return [row["ids"].split(",") for row in rows]

    def deduplicate(self) -> int:
        """Archive all but the oldest record in each duplicate group."""
        removed = 0
        for group in self.find_duplicates():
            rows = self.store.execute(
                f"""SELECT id FROM memories WHERE id IN
                    ({','.join('?' * len(group))})
                    ORDER BY created_at ASC""",
                tuple(group),
            )
            keep = rows[0]["id"]
            for row in rows[1:]:
                self.archive(row["id"], superseded_by=keep)
                removed += 1
        return removed

    def consolidate(self, memory_id: str, merged_content: str) -> MemoryRecord:
        """Supersede a memory with consolidated content; old version retained."""
        rec = self._get(memory_id)
        if rec is None:
            raise KeyError(memory_id)
        new_id = hashlib.sha256(
            f"consolidated:{memory_id}:{time.time_ns()}".encode()
        ).hexdigest()[:16]
        record = MemoryRecord(
            id=new_id,
            content=merged_content[:5000],
            category=rec.category,
            status=rec.status,
            importance=rec.importance,
            tags=rec.tags,
            source="consolidation",
            agent_id=rec.agent_id,
            version=rec.version + 1,
            created_at=now(),
            updated_at=now(),
        )
        self._insert(record)
        self.store.execute_write(
            "UPDATE memories SET status='historical', superseded_by=?, "
            "updated_at=? WHERE id=?",
            (new_id, now(), memory_id),
        )
        return record

    def archive(self, memory_id: str, superseded_by: str | None = None) -> None:
        changed = self.store.execute_write(
            "UPDATE memories SET status='archived', superseded_by=?, "
            "updated_at=? WHERE id=? AND status != 'archived'",
            (superseded_by, now(), memory_id),
        )
        if changed == 0:
            raise KeyError(f"Memory not found or already archived: {memory_id}")

    def mark_outdated(self, memory_id: str) -> None:
        changed = self.store.execute_write(
            "UPDATE memories SET status='outdated', updated_at=? "
            "WHERE id=? AND status != 'archived'",
            (now(), memory_id),
        )
        if changed == 0:
            raise KeyError(f"Memory not found or archived: {memory_id}")

    def mark_verified(self, memory_id: str) -> None:
        changed = self.store.execute_write(
            "UPDATE memories SET status='verified', updated_at=? "
            "WHERE id=? AND status != 'archived'",
            (now(), memory_id),
        )
        if changed == 0:
            raise KeyError(f"Memory not found or archived: {memory_id}")

    def stats(self) -> dict:
        by_category = {
            row["category"]: row["c"]
            for row in self.execute_category_counts()
        }
        by_status = {
            row["status"]: row["c"]
            for row in self.store.execute(
                "SELECT status, COUNT(*) c FROM memories GROUP BY status"
            )
        }
        total = self.store.execute("SELECT COUNT(*) c FROM memories")[0]["c"]
        return {"total": total, "by_category": by_category, "by_status": by_status}

    def execute_category_counts(self):
        return self.store.execute(
            "SELECT category, COUNT(*) c FROM memories GROUP BY category"
        )

    def _get(self, memory_id: str) -> MemoryRecord | None:
        rows = self.store.execute(
            "SELECT * FROM memories WHERE id=?", (memory_id,)
        )
        if not rows:
            return None
        row = rows[0]
        return MemoryRecord(
            id=row["id"], content=row["content"], category=row["category"],
            status=row["status"], importance=int(row["importance"]),
            tags=json.loads(row["tags"]), source=row["source"],
            agent_id=row["agent_id"], project=row["project"],
            version=int(row["version"]), superseded_by=row["superseded_by"],
            created_at=float(row["created_at"]), updated_at=float(row["updated_at"]),
        )

    def _insert(self, record: MemoryRecord) -> None:
        self.store.execute_write(
            """INSERT INTO memories
               (id, category, status, importance, tags, source, agent_id,
                project, content, content_hash, version, superseded_by,
                created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.id, record.category, record.status, record.importance,
                json.dumps(record.tags, ensure_ascii=False), record.source,
                record.agent_id, record.project, record.content,
                hashlib.sha256(record.content.encode()).hexdigest(),
                record.version, record.superseded_by,
                record.created_at, record.updated_at,
            ),
        )
