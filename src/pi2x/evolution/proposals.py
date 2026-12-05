"""Self-Improvement proposal lifecycle (Engine #4).

States: draft -> experimenting -> evaluated -> review -> promoted|rejected
        promoted -> rolled_back

Gating rules (blueprint restrictions, enforced here):
- draft -> experimenting requires a measurable objective, a baseline
  benchmark reference, and a rollback reference (snapshot version id).
- evaluated -> review requires benchmark evidence attached.
- review -> promoted requires the CLI human-consent gate (evolution.py);
  promotion never happens automatically or via self-evaluation alone.
- Illegal transitions raise ValueError.
"""
from __future__ import annotations

import json
import uuid

from ..memory.store import now

STATES = (
    "draft", "experimenting", "evaluated", "review",
    "promoted", "rejected", "rolled_back",
)

_ALLOWED_TRANSITIONS = {
    "draft": {"experimenting", "rejected"},
    "experimenting": {"evaluated", "rejected"},
    "evaluated": {"review", "rejected"},
    "review": {"promoted", "rejected"},
    "promoted": {"rolled_back"},
    "rolled_back": set(),
    "rejected": set(),
}


class ProposalError(ValueError):
    pass


class ProposalManager:
    def __init__(self, memory):
        self.memory = memory

    def create(
        self,
        title: str,
        target: str,
        objective: str,
        baseline_ref: str = "",
        rollback_ref: str = "",
    ) -> str:
        if not title.strip() or not objective.strip():
            raise ProposalError("Proposal needs a title and a measurable objective")
        proposal_id = f"prop-{uuid.uuid4().hex[:10]}"
        self.memory.store.execute_write(
            """INSERT INTO proposals
               (id, title, target, objective, baseline_ref, experiment_ref,
                result_ref, rollback_ref, state, evidence, created_at, decided_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)""",
            (
                proposal_id, title.strip()[:200], target.strip()[:200],
                objective.strip()[:2000], baseline_ref, "", "", rollback_ref,
                "draft", "[]", now(),
            ),
        )
        return proposal_id

    def get(self, proposal_id: str) -> dict:
        rows = self.memory.store.execute(
            "SELECT * FROM proposals WHERE id=?", (proposal_id,)
        )
        if not rows:
            raise KeyError(f"Proposal not found: {proposal_id}")
        row = dict(rows[0])
        row["evidence"] = json.loads(row["evidence"] or "[]")
        return row

    def transition(
        self, proposal_id: str, new_state: str, evidence: list[dict] | None = None,
    ) -> dict:
        proposal = self.get(proposal_id)
        current = proposal["state"]
        if new_state not in _ALLOWED_TRANSITIONS.get(current, set()):
            raise ProposalError(
                f"Illegal transition {current} -> {new_state} for {proposal_id}"
            )
        if new_state == "experimenting":
            if not proposal["objective"] or not proposal["baseline_ref"]:
                raise ProposalError(
                    "Experimenting requires a measurable objective and a "
                    "baseline benchmark reference"
                )
            if not proposal["rollback_ref"]:
                raise ProposalError(
                    "Experimenting requires a rollback reference (snapshot id)"
                )
        if new_state == "review":
            benchmark_evidence = [
                e for e in (evidence or []) if e.get("kind") == "benchmark"
            ]
            if not benchmark_evidence and not any(
                e.get("kind") == "benchmark" for e in proposal["evidence"]
            ):
                raise ProposalError(
                    "Moving to review requires benchmark evidence"
                )
        merged = list(proposal["evidence"]) + [
            e for e in (evidence or []) if e not in proposal["evidence"]
        ]
        decided = now() if new_state in {"promoted", "rejected", "rolled_back"} else None
        self.memory.store.execute_write(
            """UPDATE proposals SET state=?, evidence=?, decided_at=?
               WHERE id=?""",
            (new_state, json.dumps(merged, ensure_ascii=False)[:60000],
             decided, proposal_id),
        )
        self.memory.remember(
            f"Proposal {proposal_id} transitioned {current} -> {new_state}",
            category="evolution", importance=3,
            tags=["proposal", proposal_id], source="proposal-manager",
        )
        return self.get(proposal_id)

    def list(self, state: str | None = None) -> list[dict]:
        sql = "SELECT id, title, target, state, created_at FROM proposals"
        params: tuple = ()
        if state:
            sql += " WHERE state=?"
            params = (state,)
        sql += " ORDER BY created_at DESC"
        return [dict(r) for r in self.memory.store.execute(sql, params)]
