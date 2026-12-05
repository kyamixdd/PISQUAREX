"""Dynamic Agent Lifecycle Manager (DALM).

Manages the persistent agent registry: seeding the permanent roster,
detecting capability gaps, reuse-first specialist search, dynamic agent
creation with validation, assignment, archival, reactivation, and the
append-only lifecycle audit trail. Provider-independent: no model calls.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from pathlib import Path

from ..evolution.metrics import AgentMetricsStore
from ..memory.store import now
from .roster import ROSTER

STATES = (
    "AVAILABLE", "ACTIVE", "BUSY", "PAUSED", "EVALUATING",
    "ARCHIVED", "REACTIVATING", "DISABLED", "FAILED",
)

_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "AVAILABLE": {"ACTIVE", "BUSY", "PAUSED", "EVALUATING", "DISABLED", "ARCHIVED"},
    "ACTIVE": {"BUSY", "AVAILABLE", "PAUSED", "EVALUATING", "FAILED", "ARCHIVED"},
    "BUSY": {"ACTIVE", "AVAILABLE", "FAILED", "ARCHIVED"},
    "PAUSED": {"AVAILABLE", "ARCHIVED", "DISABLED"},
    "EVALUATING": {"AVAILABLE", "ARCHIVED", "FAILED"},
    "ARCHIVED": {"REACTIVATING"},
    "REACTIVATING": {"AVAILABLE", "ARCHIVED"},
    "DISABLED": {"AVAILABLE", "ARCHIVED"},
    "FAILED": {"AVAILABLE", "DISABLED", "ARCHIVED"},
}

GAP_THRESHOLD = 0.34
_ESCALATION_KEYWORDS = ("override", "consent", "bypass", "policy")

# Minimal inherited tool permissions for dynamic agents: the same
# consent-gated tool surface every built-in specialist uses.
_DEFAULT_TOOL_PERMISSIONS = (
    "workspace_list", "workspace_read", "workspace_search",
    "workspace_preview_write", "workspace_write", "workspace_rollback",
    "run_command", "memory_remember", "memory_retrieve",
)


class LifecycleError(ValueError):
    pass


def _tokens(text: str) -> set[str]:
    raw = {
        w for w in re.findall(r"[a-z0-9_-]{2,}", text.lower())
        if w not in {"the", "a", "an", "for", "and", "with", "of", "to", "in", "on"}
    }
    # Light stemming: fold plural/gerund variants so "tests" matches "test".
    folded = set()
    for word in raw:
        folded.add(word)
        if word.endswith("ies") and len(word) > 4:
            folded.add(word[:-3] + "y")
        elif word.endswith("es") and len(word) > 4:
            folded.add(word[:-2])
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            folded.add(word[:-1])
        if word.endswith("ing") and len(word) > 5:
            folded.add(word[:-3])
        elif word.endswith("ed") and len(word) > 4:
            folded.add(word[:-2])
    return folded


class AgentLifecycleManager:
    def __init__(self, memory):
        self.memory = memory

    # -- audit -------------------------------------------------------------

    def _record(
        self, agent_id: str, mur_id: str, action: str, from_state: str,
        to_state: str, actor: str = "system", task_id: str = "",
        reason: str = "", detail: dict | None = None,
    ) -> str:
        entry_id = hashlib.sha256(
            f"lc:{time.time_ns()}:{agent_id}:{action}".encode()
        ).hexdigest()[:16]
        self.memory.store.execute_write(
            """INSERT INTO agent_lifecycle
               (id, agent_id, mur_id, action, from_state, to_state, actor,
                task_id, reason, detail, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                entry_id, agent_id, mur_id, action, from_state, to_state,
                actor[:100], task_id[:120], reason[:1000],
                json.dumps(detail or {}, ensure_ascii=False)[:8000], now(),
            ),
        )
        return entry_id

    # -- seeding -------------------------------------------------------------

    def ensure_permanent_roster(self, registry) -> int:
        """Seed the 62 permanent roles with class + MUR-ID. Idempotent."""
        seeded_key = "agent_roster_seeded_v1"
        if self.memory.store.get_meta(seeded_key):
            return 0
        ts = now()
        inserted = 0
        for agent in registry.all():
            entry = ROSTER.get(agent.id)
            if entry is None:
                continue
            changed = self.memory.store.execute_write(
                """INSERT OR IGNORE INTO agent_registry
                   (id, mur_id, name, agent_class, origin, specialization,
                    description, system_instructions, capability_profile,
                    tool_permissions, model_preferences, memory_refs,
                    evaluation_criteria, version, config_version_id,
                    lifecycle_state, created_by, created_at, updated_at)
                   VALUES (?,?,?,?,'permanent',?,'','','[]','[]','{}','[]',
                           '[]',1,'','AVAILABLE','system',?,?)""",
                (
                    agent.id, entry["mur_id"], agent.name, entry["agent_class"],
                    entry["specialization"], ts, ts,
                ),
            )
            if changed:
                inserted += 1
                self._record(
                    agent.id, entry["mur_id"], "register", "", "AVAILABLE",
                    actor="system", reason="permanent roster seed",
                )
        self.memory.store.set_meta(seeded_key, str(now()))
        return inserted

    # -- reads -------------------------------------------------------------

    def get(self, agent_id: str) -> dict | None:
        rows = self.memory.store.execute(
            "SELECT * FROM agent_registry WHERE id=?", (agent_id,)
        )
        return _row_to_agent(rows[0]) if rows else None

    def list(
        self, agent_class: str | None = None, state: str | None = None,
        origin: str | None = None,
    ) -> list[dict]:
        sql = "SELECT * FROM agent_registry"
        conditions, params = [], []
        if agent_class:
            conditions.append("agent_class=?")
            params.append(agent_class)
        if state:
            conditions.append("lifecycle_state=?")
            params.append(state)
        if origin:
            conditions.append("origin=?")
            params.append(origin)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY mur_id"
        return [_row_to_agent(row) for row in self.memory.store.execute(sql, tuple(params))]

    def history(self, agent_id: str, limit: int = 100) -> list[dict]:
        return [
            dict(row) for row in self.memory.store.execute(
                """SELECT * FROM agent_lifecycle WHERE agent_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (agent_id, max(1, min(limit, 500))),
            )
        ]

    def assignments(self, agent_id: str | None = None) -> list[dict]:
        sql = "SELECT * FROM agent_assignments"
        params: tuple = ()
        if agent_id:
            sql += " WHERE agent_id=?"
            params = (agent_id,)
        sql += " ORDER BY created_at DESC"
        return [dict(row) for row in self.memory.store.execute(sql, params)]

    # -- gap detection and reuse search ------------------------------------

    def _scored_candidates(self, task_text: str, include_archived: bool = False):
        tokens = _tokens(task_text)
        if not tokens:
            return []
        candidates: list[tuple[float, str, str]] = []
        for agent in self.list():
            if agent["lifecycle_state"] == "ARCHIVED" and not include_archived:
                continue
            profile_tokens = agent["capability_profile"]
            if isinstance(profile_tokens, str):
                try:
                    profile_tokens = json.loads(profile_tokens)
                except (json.JSONDecodeError, TypeError):
                    profile_tokens = []
            profile = _tokens(
                agent["specialization"] + " " + agent["id"].replace("_", " ")
                + " " + " ".join(str(c) for c in profile_tokens)
            )
            if not profile:
                continue
            overlap = len(tokens & profile)
            if not overlap:
                continue
            # Coverage ratio: fraction of the task's tokens the profile
            # explains. Single spurious word matches score low; a profile
            # covering most of the request scores high.
            score = round(overlap / len(tokens), 4)
            candidates.append((score, agent["id"], agent["mur_id"]))
        candidates.sort(reverse=True)
        return candidates

    def detect_gap(self, task_text: str) -> dict:
        candidates = self._scored_candidates(task_text)
        best_score = candidates[0][0] if candidates else 0.0
        return {
            "gap": best_score < GAP_THRESHOLD,
            "candidates": [
                {"agent_id": cid, "mur_id": mid, "score": score}
                for score, cid, mid in candidates[:8]
            ],
            "best_score": best_score,
        }

    def find_reusable(self, task_text: str) -> list[dict]:
        """Tiered reuse search: permanent AVAILABLE, dynamic live, archived."""
        candidates = self._scored_candidates(task_text, include_archived=True)
        tiers: dict[str, str] = {}
        for score, agent_id, mur_id in candidates:
            agent = self.get(agent_id)
            if agent is None:
                continue
            if agent["origin"] == "permanent" and agent["lifecycle_state"] == "AVAILABLE":
                tier = "permanent"
            elif agent["origin"] == "dynamic" and agent["lifecycle_state"] in {
                "AVAILABLE", "ACTIVE",
            }:
                tier = "dynamic-live"
            elif agent["lifecycle_state"] == "ARCHIVED":
                tier = "dynamic-archived"
            else:
                tier = "other"
            tiers[agent_id] = tier
        ordered = {"permanent": 0, "dynamic-live": 1, "dynamic-archived": 2, "other": 3}
        metrics = AgentMetricsStore(self.memory).snapshot()
        ranked = sorted(
            candidates,
            key=lambda c: (
                ordered.get(tiers.get(c[1], "other"), 9),
                -c[0],
                -min(1.0, metrics.get(c[1], {}).get("pass_rate") or 0.5),
                c[1],
            ),
        )
        return [
            {
                "agent_id": agent_id,
                "mur_id": mur_id,
                "score": score,
                "tier": tiers.get(agent_id, "other"),
                "performance_score": metrics.get(agent_id, {}).get("pass_rate"),
            }
            for score, agent_id, mur_id in ranked[:8]
        ]

    # -- dynamic agent lifecycle ---------------------------------------------

    def _next_dynamic_mur_id(self) -> str:
        rows = self.memory.store.execute(
            "SELECT mur_id FROM agent_registry WHERE mur_id LIKE 'MUR-DYN-%' "
            "ORDER BY mur_id DESC LIMIT 1"
        )
        if rows:
            last = int(rows[0]["mur_id"].rsplit("-", 1)[-1])
        else:
            last = 0
        return f"MUR-DYN-{last + 1:04d}"

    def create_dynamic(self, spec: dict, actor: str = "agent_creator") -> dict:
        name = str(spec.get("name", "")).strip()
        specialization = str(spec.get("specialization", "")).strip()
        description = str(spec.get("description", "")).strip()
        instructions = str(spec.get("system_instructions", "")).strip()
        capabilities = spec.get("capability_profile") or []
        criteria = spec.get("evaluation_criteria") or []
        missing = [
            field for field, value in (
                ("name", name), ("specialization", specialization),
                ("description", description),
                ("system_instructions", instructions),
                ("capability_profile", capabilities),
                ("evaluation_criteria", criteria),
            ) if not value
        ]
        if missing:
            self._record("unknown", "", "validation_error", "", "", actor,
                         reason=f"missing fields: {missing}")
            raise LifecycleError(f"Dynamic agent spec missing fields: {missing}")
        blob = f"{name} {specialization} {description} {instructions}".lower()
        escalation = [w for w in _ESCALATION_KEYWORDS if w in blob]
        if escalation:
            self._record("unknown", "", "validation_error", "", "", actor,
                         reason=f"permission-escalation keywords: {escalation}")
            raise LifecycleError(
                "Dynamic agent spec contains permission-escalation language: "
                f"{escalation}. Governance cannot be bypassed via new agents."
            )
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24] or "specialist"
        agent_id = f"dyn_{slug}_{uuid.uuid4().hex[:6]}"
        mur_id = self._next_dynamic_mur_id()
        if self._similar_exists(specialization, name):
            self._record(agent_id, mur_id, "validation_error", "", "", actor,
                         reason="duplicate specialization")
            raise LifecycleError(
                "An existing specialist already covers this capability; "
                "reuse or adapt it instead of creating a duplicate."
            )
        version_id = self._snapshot_config(agent_id, mur_id, instructions, actor)
        ts = now()
        self.memory.store.execute_write(
            """INSERT INTO agent_registry
               (id, mur_id, name, agent_class, origin, specialization,
                description, system_instructions, capability_profile,
                tool_permissions, model_preferences, memory_refs,
                evaluation_criteria, version, config_version_id,
                lifecycle_state, created_by, created_at, updated_at)
               VALUES (?,?,?,'dynamic','dynamic',?,?,?,?,?,?,?,?,1,?,'AVAILABLE',?,?,?)""",
            (
                agent_id, mur_id, name, specialization, description,
                instructions,
                json.dumps([str(c)[:80] for c in capabilities][:30]),
                json.dumps(_DEFAULT_TOOL_PERMISSIONS),
                json.dumps(spec.get("model_preferences", {})),
                json.dumps(spec.get("memory_refs", [])),
                json.dumps([str(c)[:300] for c in criteria][:20]),
                version_id, actor[:100], ts, ts,
            ),
        )
        self._record(agent_id, mur_id, "register", "", "AVAILABLE", actor,
                     reason="dynamic agent created")
        return self.get(agent_id)

    def _similar_exists(self, specialization: str, name: str) -> bool:
        tokens = _tokens(specialization + " " + name)
        for agent in self.list():
            if agent["lifecycle_state"] == "ARCHIVED":
                continue
            profile = _tokens(agent["specialization"] + " " + agent["name"])
            if profile and len(tokens & profile) >= max(2, len(tokens) - 1):
                return True
        return False

    def _snapshot_config(
        self, agent_id: str, mur_id: str, instructions: str, actor: str,
    ) -> str:
        version_id = hashlib.sha256(
            f"roster:{agent_id}:{instructions}:{time.time_ns()}".encode()
        ).hexdigest()[:16]
        self.memory.store.execute_write(
            """INSERT INTO config_versions
               (id, kind, key, payload, sha256, created_at, promoted_from)
               VALUES (?,?,?,?,?,?,?)""",
            (
                version_id, "roster", agent_id, instructions,
                hashlib.sha256(instructions.encode()).hexdigest(), now(),
                actor,
            ),
        )
        return version_id

    def assign(
        self, agent_id: str, task_id: str, session_id: str = "",
        objective: str = "", assigned_by: str = "boss",
    ) -> dict:
        agent = self.get(agent_id)
        if agent is None:
            raise LifecycleError(f"Unknown agent: {agent_id}")
        errors = []
        if agent["lifecycle_state"] not in {"AVAILABLE", "ACTIVE"}:
            errors.append(f"state is {agent['lifecycle_state']}")
        if agent["origin"] == "dynamic" and not agent["system_instructions"]:
            errors.append("dynamic agent has empty system_instructions")
        if agent["origin"] == "dynamic" and not agent["capability_profile"]:
            errors.append("dynamic agent has empty capability profile")
        blob = agent["system_instructions"].lower()
        if any(w in blob for w in _ESCALATION_KEYWORDS):
            errors.append("permission-escalation language in instructions")
        assignment_id = hashlib.sha256(
            f"as:{time.time_ns()}:{agent_id}:{task_id}".encode()
        ).hexdigest()[:16]
        if errors:
            self._record(
                agent_id, agent["mur_id"], "validation_error",
                agent["lifecycle_state"], agent["lifecycle_state"], assigned_by,
                task_id, "; ".join(errors),
            )
            raise LifecycleError(
                f"Assignment validation failed for {agent_id}: {'; '.join(errors)}"
            )
        self.memory.store.execute_write(
            """INSERT INTO agent_assignments
               (id, agent_id, task_id, session_id, objective, state,
                assigned_by, validated, outcome, created_at, finished_at)
               VALUES (?,?,?,?,?,'assigned',?,1,'',?,NULL)""",
            (assignment_id, agent_id, task_id[:120], session_id[:120],
             objective[:2000], assigned_by[:100], now()),
        )
        self._transition(agent_id, "BUSY", actor=assigned_by, task_id=task_id,
                         action="assign", reason="task assignment")
        return {"assignment_id": assignment_id, "agent_id": agent_id,
                "task_id": task_id, "state": "assigned"}

    def release(self, assignment_id: str, outcome: str = "completed") -> dict:
        rows = self.memory.store.execute(
            "SELECT * FROM agent_assignments WHERE id=?", (assignment_id,)
        )
        if not rows:
            raise KeyError(f"Assignment not found: {assignment_id}")
        row = rows[0]
        if row["state"] in {"completed", "failed", "released"}:
            raise LifecycleError(f"Assignment already finished: {row['state']}")
        final = outcome if outcome in {"completed", "failed"} else "completed"
        self.memory.store.execute_write(
            "UPDATE agent_assignments SET state=?, outcome=?, finished_at=? "
            "WHERE id=?",
            (final, outcome[:200], now(), assignment_id),
        )
        agent = self.get(row["agent_id"])
        if agent and agent["lifecycle_state"] == "BUSY":
            self._transition(row["agent_id"], "AVAILABLE", actor="system",
                             task_id=row["task_id"], action="release",
                             reason=f"assignment {final}")
        return {"assignment_id": assignment_id, "state": final}

    def archive(self, agent_id: str, reason: str = "", actor: str = "agent_creator") -> dict:
        agent = self.get(agent_id)
        if agent is None:
            raise LifecycleError(f"Unknown agent: {agent_id}")
        if agent["origin"] == "permanent":
            raise LifecycleError("Permanent specialists cannot be archived")
        if agent["lifecycle_state"] == "BUSY":
            raise LifecycleError("Cannot archive a BUSY agent; release first")
        self._transition(agent_id, "ARCHIVED", actor=actor, action="archive",
                         reason=reason)
        return self.get(agent_id)

    def reactivate(self, query_or_id: str, actor: str = "agent_creator") -> dict:
        agent = self.get(query_or_id)
        if agent is None or agent["lifecycle_state"] != "ARCHIVED":
            matches = self._search_archived(query_or_id)
            if not matches:
                raise LifecycleError(
                    f"No archived dynamic agent matches: {query_or_id}"
                )
            agent = self.get(matches[0]["id"])
        if agent["origin"] != "dynamic":
            raise LifecycleError("Only dynamic agents can be reactivated")
        if self._similar_exists(agent["specialization"], agent["name"]):
            raise LifecycleError(
                "A live agent with the same capability exists; no duplicate "
                "reactivation needed."
            )
        version_id = self._snapshot_config(
            agent["id"], agent["mur_id"], agent["system_instructions"], actor,
        )
        self.memory.store.execute_write(
            "UPDATE agent_registry SET version=version+1, config_version_id=?, "
            "updated_at=? WHERE id=?",
            (version_id, now(), agent["id"]),
        )
        self._transition(agent["id"], "REACTIVATING", actor=actor,
                         action="reactivate", reason="archived specialist restored")
        self._transition(agent["id"], "AVAILABLE", actor=actor,
                         action="state_change", reason="reactivation complete")
        self._record(agent["id"], agent["mur_id"], "version_bump",
                     "REACTIVATING", "AVAILABLE", actor,
                     reason="config version bumped on reactivation")
        return self.get(agent["id"])

    def _search_archived(self, query: str) -> list[dict]:
        tokens = _tokens(query)
        scored = []
        for agent in self.list(origin="dynamic", state="ARCHIVED"):
            profile = _tokens(
                agent["specialization"] + " " + agent["name"] + " "
                + agent["description"]
            )
            score = len(tokens & profile)
            if score:
                scored.append((score, agent))
        scored.sort(key=lambda item: -item[0])
        return [agent for _, agent in scored[:8]]

    def _transition(
        self, agent_id: str, to_state: str, actor: str = "system",
        task_id: str = "", action: str = "state_change", reason: str = "",
    ) -> None:
        agent = self.get(agent_id)
        if agent is None:
            raise LifecycleError(f"Unknown agent: {agent_id}")
        from_state = agent["lifecycle_state"]
        if to_state not in _ALLOWED_TRANSITIONS.get(from_state, set()):
            raise LifecycleError(
                f"Illegal lifecycle transition {from_state} -> {to_state} "
                f"for {agent_id}"
            )
        self.memory.store.execute_write(
            "UPDATE agent_registry SET lifecycle_state=?, updated_at=? WHERE id=?",
            (to_state, now(), agent_id),
        )
        self._record(agent_id, agent["mur_id"], action, from_state, to_state,
                     actor, task_id, reason)

    def evaluate(self, agent_id: str) -> dict:
        agent = self.get(agent_id)
        if agent is None:
            raise LifecycleError(f"Unknown agent: {agent_id}")
        history_rows = [
            dict(r) for r in self.memory.store.execute(
                """SELECT outcome, duration_s, cost_usd FROM work_history
                   WHERE agent_id=? ORDER BY created_at DESC LIMIT 100""",
                (agent_id,),
            )
        ]
        total = len(history_rows)
        verified = sum(1 for r in history_rows if r["outcome"] == "PARTIALLY_VERIFIED")
        failed = sum(1 for r in history_rows if r["outcome"] == "FAILED")
        metrics_rows = self.memory.store.execute(
            """SELECT SUM(tasks_total) t, SUM(tasks_pass) p, SUM(tool_errors) e
               FROM agent_metrics WHERE agent_id=?""",
            (agent_id,),
        )
        row = metrics_rows[0] if metrics_rows else None
        evaluation = {
            "agent_id": agent_id,
            "mur_id": agent["mur_id"],
            "work_history_tasks": total,
            "partially_verified": verified,
            "failed": failed,
            "failure_rate": round(failed / total, 4) if total else None,
            "tasks_total": row["t"] if row else 0,
            "tasks_pass": row["p"] if row else 0,
            "tool_errors": row["e"] if row else 0,
            "note": "Agent self-reports are not verification; outcomes rely "
                    "on recorded evidence states.",
        }
        self._record(agent_id, agent["mur_id"], "state_change",
                     agent["lifecycle_state"], agent["lifecycle_state"],
                     actor="system", reason="evaluation recorded",
                     detail=evaluation)
        return evaluation

    def rebuild_state(self, agent_id: str) -> str | None:
        rows = self.memory.store.execute(
            """SELECT to_state FROM agent_lifecycle WHERE agent_id=?
               AND action != 'validation_error'
               ORDER BY created_at DESC LIMIT 1""",
            (agent_id,),
        )
        return rows[0]["to_state"] if rows else None


def _row_to_agent(row) -> dict:
    agent = dict(row)
    for json_field in (
        "capability_profile", "tool_permissions", "model_preferences",
        "memory_refs", "evaluation_criteria",
    ):
        try:
            agent[json_field] = json.loads(agent[json_field] or "[]")
        except (json.JSONDecodeError, TypeError):
            agent[json_field] = []
    return agent


class DynamicAgentSource:
    """Yields Agent objects for live dynamic agents, for the registry."""

    def __init__(self, memory, agents_dir: Path | None = None):
        self.manager = AgentLifecycleManager(memory)
        self.memory = memory
        self.agents_dir = (
            Path(agents_dir)
            if agents_dir
            else Path(__file__).resolve().parents[3] / "agents"
        )

    def __call__(self) -> list:
        from ..registry import Agent

        agents = []
        for agent in self.manager.list(origin="dynamic"):
            if agent["lifecycle_state"] in {"ARCHIVED", "DISABLED", "FAILED"}:
                continue
            constitution = self._constitution()
            agents.append(Agent(
                id=agent["id"], name=agent["name"],
                prompt=(constitution + "\n\n" + agent["system_instructions"])
                if constitution else agent["system_instructions"],
            ))
        return agents

    def _constitution(self) -> str:
        cached = self.memory.store.get_meta("lifecycle_constitution_cache")
        if cached:
            return cached
        path = self.agents_dir / "ENGINEERING_CONSTITUTION.md"
        if path.is_file():
            try:
                constitution = path.read_text(encoding="utf-8")
                self.memory.store.set_meta(
                    "lifecycle_constitution_cache", constitution
                )
                return constitution
            except OSError:
                return ""
        return ""
