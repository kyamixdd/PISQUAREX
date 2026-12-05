"""Individual agent memory: namespaces, shared knowledge, evaluation.

Every agent — permanent, dynamic, archived, or reactivated — owns a private
memory namespace scoped by its agent_id, with six categories (identity,
episodic, semantic, procedural, failure, evolution). Verified knowledge can
be published to the shared network with provenance; other agents retrieve it
demoted below personal memory. Retrieval feedback records which memories
actually informed each task, so memory usefulness is measurable.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from .store import now

SHARED_SCORE_DEMOTION = 0.6
STALE_DAYS = 90


class AgentMemory:
    def __init__(self, memory):
        self.memory = memory

    # -- writing ------------------------------------------------------------

    def remember_agent(
        self, agent_id: str, content: str, category: str = "note",
        importance: int = 3, tags: list[str] | None = None,
        source: str = "agent", status: str = "active",
    ) -> dict:
        if not agent_id:
            raise ValueError("Agent memory requires an agent_id")
        return self.memory.remember(
            content, category=category, importance=importance, tags=tags,
            source=source, agent_id=agent_id, status=status,
        )

    # -- retrieval ------------------------------------------------------------

    def retrieve_for_agent(
        self, agent_id: str, query: str, limit: int = 8,
        include_shared: bool = True,
    ) -> list[dict]:
        """Personal memories first; shared knowledge fills remaining slots
        demoted below personal results. Bounded — never the full history."""
        limit = max(1, min(int(limit), 30))
        personal = []
        for status in ("active", "verified", "unverified"):
            personal.extend(self.memory.retriever.retrieve(
                query, limit=limit, agent_id=agent_id, status=status
            ))
        personal = list({record.id: record for record in personal}.values())[:limit]
        results: list[dict] = []
        seen_ids: set[str] = set()
        seen_content: set[str] = set()
        for record in personal:
            item = record.__dict__ if hasattr(record, "__dict__") else _record_to_dict(record)
            item["origin"] = "personal"
            seen_ids.add(item["id"])
            seen_content.add(item["content"])
            results.append(item)
        remaining = limit - len(results)
        if include_shared and remaining > 0:
            shared = self.memory.retriever.retrieve(
                query, limit=remaining * 2, visibility="shared", status="verified"
            )
            shared.extend(self.memory.retrieve_global_shared(query, limit=remaining * 2))
            for record in shared:
                item = record.__dict__ if hasattr(record, "__dict__") else _record_to_dict(record)
                if item["id"] in seen_ids or item["content"] in seen_content:
                    continue
                if (
                    item.get("agent_id") == agent_id
                    and item.get("project") == self.memory.root.name
                ):
                    # Own published knowledge is personal, not shared intel.
                    continue
                item["origin"] = "shared"
                item["importance"] = max(
                    1, int(item.get("importance", 3) * SHARED_SCORE_DEMOTION)
                )
                seen_ids.add(item["id"])
                seen_content.add(item["content"])
                results.append(item)
                remaining -= 1
                if remaining <= 0:
                    break
        return results

    # -- shared knowledge network -------------------------------------------

    def publish(self, agent_id: str, memory_id: str, task_id: str = "") -> dict:
        """Publish verified knowledge to the shared network.

        Gate: only the owning agent may publish, and only memories whose
        status is 'verified'. Unverified claims stay private.
        """
        record = self.memory.retriever.get_by_id(memory_id)
        if record is None:
            raise ValueError(f"Memory not found: {memory_id}")
        if record.agent_id != agent_id:
            raise ValueError(
                f"Memory {memory_id} does not belong to agent {agent_id}"
            )
        if record.status != "verified":
            raise ValueError(
                "Only verified memories can be published to the shared "
                f"network (status={record.status}). Verify it first."
            )
        self.memory.store.execute_write(
            """UPDATE memories SET visibility='shared', published_from_task=?,
               published_at=?, updated_at=? WHERE id=?""",
            (task_id[:120], now(), now(), memory_id),
        )
        shared_memory_id = self.memory.publish_to_global_memory(record, task_id)
        return {
            "memory_id": memory_id,
            "global_memory_id": shared_memory_id,
            "visibility": "shared",
            "origin_agent": agent_id,
            "published_from_task": task_id,
            "published_at": now(),
            "status": record.status,
        }

    def unpublish(self, agent_id: str, memory_id: str) -> dict:
        record = self.memory.retriever.get_by_id(memory_id)
        if record is None:
            raise ValueError(f"Memory not found: {memory_id}")
        if record.agent_id != agent_id:
            raise ValueError(f"Memory {memory_id} does not belong to agent {agent_id}")
        self.memory.store.execute_write(
            "UPDATE memories SET visibility='private', updated_at=? WHERE id=?",
            (now(), memory_id),
        )
        self.memory.unpublish_global_memory(memory_id)
        return {"memory_id": memory_id, "visibility": "private"}

    def retrieve_shared(self, query: str, limit: int = 8) -> list[dict]:
        records = self.memory.retriever.retrieve(
            query, limit=limit, visibility="shared"
        )
        records.extend(self.memory.retrieve_global_shared(query, limit=limit))
        results = []
        seen_ids = set()
        seen_content = set()
        for record in records:
            item = record.__dict__ if hasattr(record, "__dict__") else _record_to_dict(record)
            if item["id"] in seen_ids or item["content"] in seen_content:
                continue
            item["origin"] = "shared"
            seen_ids.add(item["id"])
            seen_content.add(item["content"])
            results.append(item)
        return results

    # -- retrieval feedback ---------------------------------------------------

    def record_retrieval_feedback(
        self, memory_ids: list[str], agent_id: str, task_id: str,
        used_ids: set[str] | None = None,
    ) -> int:
        used_ids = used_ids or set()
        count = 0
        for memory_id in memory_ids[:30]:
            feedback_id = uuid.uuid4().hex
            self.memory.store.execute_write(
                """INSERT INTO memory_feedback
                   (id, memory_id, agent_id, task_id, used, created_at)
                   VALUES (?,?,?,?,?,?)""",
                (feedback_id, memory_id, agent_id, task_id[:120],
                 1 if memory_id in used_ids else 0, now()),
            )
            count += 1
        return count

    # -- stats and evaluation ---------------------------------------------------

    def memory_stats(self, agent_id: str) -> dict:
        by_category = {
            row["category"]: row["c"]
            for row in self.memory.store.execute(
                "SELECT category, COUNT(*) c FROM memories WHERE agent_id=? "
                "GROUP BY category",
                (agent_id,),
            )
        }
        by_status = {
            row["status"]: row["c"]
            for row in self.memory.store.execute(
                "SELECT status, COUNT(*) c FROM memories WHERE agent_id=? "
                "GROUP BY status",
                (agent_id,),
            )
        }
        total = self.memory.store.execute(
            "SELECT COUNT(*) c FROM memories WHERE agent_id=?", (agent_id,)
        )[0]["c"]
        shared = self.memory.store.execute(
            "SELECT COUNT(*) c FROM memories WHERE agent_id=? AND visibility='shared'",
            (agent_id,),
        )[0]["c"]
        feedback = self.memory.store.execute(
            """SELECT COUNT(*) total, COALESCE(SUM(used),0) used
               FROM memory_feedback WHERE agent_id=?""",
            (agent_id,),
        )[0]
        stale = self.memory.store.execute(
            """SELECT COUNT(*) c FROM memories WHERE agent_id=?
               AND status='active' AND updated_at < ?""",
            (agent_id, now() - STALE_DAYS * 86400),
        )[0]["c"]
        dup_groups = self.memory.store.execute(
            """SELECT COUNT(*) c FROM (
                 SELECT content_hash FROM memories WHERE agent_id=?
                 GROUP BY content_hash HAVING COUNT(*) > 1
               )""",
            (agent_id,),
        )[0]["c"]
        return {
            "agent_id": agent_id,
            "total": total,
            "by_category": by_category,
            "by_status": by_status,
            "shared": shared,
            "feedback": {
                "retrievals": feedback["total"],
                "used": feedback["used"],
                "hit_rate": round(feedback["used"] / feedback["total"], 4)
                if feedback["total"] else None,
            },
            "stale": stale,
            "duplicate_groups": dup_groups,
        }

    def evaluation_summary(self) -> dict:
        rows = self.memory.store.execute(
            """SELECT COUNT(*) total, COALESCE(SUM(used),0) used
               FROM memory_feedback"""
        )[0]
        dup_groups = self.memory.store.execute(
            """SELECT COUNT(*) c FROM (
                 SELECT content_hash FROM memories
                 GROUP BY content_hash HAVING COUNT(*) > 1
               )"""
        )[0]["c"]
        stale = self.memory.store.execute(
            """SELECT COUNT(*) c FROM memories
               WHERE status='active' AND updated_at < ?""",
            (now() - STALE_DAYS * 86400,),
        )[0]["c"]
        shared = self.memory.store.execute(
            "SELECT COUNT(*) c FROM memories WHERE visibility='shared'"
        )[0]["c"]
        agents = self.memory.store.execute(
            "SELECT COUNT(DISTINCT agent_id) c FROM memories WHERE agent_id IS NOT NULL"
        )[0]["c"]
        return {
            "agents_with_memory": agents,
            "feedback": {
                "retrievals": rows["total"],
                "used": rows["used"],
                "hit_rate": round(rows["used"] / rows["total"], 4)
                if rows["total"] else None,
            },
            "duplicate_groups": dup_groups,
            "stale_memories": stale,
            "shared_memories": shared,
        }

    # -- evolution history ---------------------------------------------------

    def evolution_history(self, agent_id: str) -> list[dict]:
        return [
            {
                "version_id": row["id"],
                "sha256": row["sha256"],
                "created_at": row["created_at"],
                "promoted_from": row["promoted_from"],
            }
            for row in self.memory.store.execute(
                """SELECT id, sha256, created_at, promoted_from
                   FROM config_versions WHERE key=? AND kind='roster'
                   ORDER BY created_at""",
                (agent_id,),
            )
        ]

    # -- export ----------------------------------------------------------------

    def export_agent(
        self, agent_id: str, fmt: str = "json", out_path: Path | None = None,
    ) -> str:
        memories = self.memory.retriever.list_records(limit=1000)
        own = [m for m in memories if m.agent_id == agent_id]
        history = self.memory.work_history(agent_id=agent_id, limit=500)
        evolution = self.evolution_history(agent_id)
        stats = self.memory_stats(agent_id)
        if fmt == "markdown":
            content = self._render_career_markdown(
                agent_id, own, history, evolution, stats
            )
        else:
            content = json.dumps({
                "agent_id": agent_id,
                "stats": stats,
                "memories": [_record_to_dict(m) for m in own],
                "work_history": history,
                "evolution_history": evolution,
            }, indent=2, ensure_ascii=False, default=str)
        if out_path is None:
            return content
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        return str(out_path)

    def _render_career_markdown(
        self, agent_id: str, memories: list, history: list[dict],
        evolution: list[dict], stats: dict,
    ) -> str:
        mur_id = ""
        rows = self.memory.store.execute(
            "SELECT mur_id FROM agent_registry WHERE id=?", (agent_id,)
        )
        if rows:
            mur_id = rows[0]["mur_id"]
        lines = [
            f"# Agent Career — {agent_id}",
            "",
            f"MUR-ID: {mur_id or '(unregistered)'}",
            "",
            "## Summary",
            f"- Total memories: {stats['total']}",
            f"- Shared knowledge: {stats['shared']}",
            f"- Retrieval hit rate: {stats['feedback']['hit_rate']}",
            f"- Duplicate groups: {stats['duplicate_groups']}",
            f"- Stale memories: {stats['stale']}",
            "",
            "## Work History",
            "",
        ]
        for entry in history[:50]:
            lines.append(
                f"- **{entry['task_id'] or 'task'}** — {entry['objective'][:120]} "
                f"({entry['outcome']})"
            )
        lines.extend(["", "## Knowledge", ""])
        for record in memories[:50]:
            lines.append(
                f"- [{record.category}/{record.status}] {record.content[:160]}"
            )
        lines.extend(["", "## Evolution", ""])
        for version in evolution:
            lines.append(
                f"- {version['version_id'][:12]} — "
                f"{version['promoted_from'] or 'initial'} "
                f"({version['created_at']:.0f})"
            )
        return "\n".join(lines) + "\n"

    # -- backup ----------------------------------------------------------------

    def backup(self, out_path: Path | str | None = None) -> Path:
        if out_path is None:
            backup_dir = self.memory.state_dir / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            out_path = backup_dir / f"memory-{stamp}.db"
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self.memory.store.backup(out_path)
        return out_path


def _record_to_dict(record) -> dict:
    from dataclasses import asdict

    data = asdict(record)
    return data
