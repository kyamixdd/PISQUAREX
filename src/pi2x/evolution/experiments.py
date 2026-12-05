"""Isolated experiment runner (Engines #4 and #6).

Experiments run in a sandbox directory under <workspace>/.pi2x/
experiments/<proposal_id>/ — never the user's actual workspace. The
sandbox gets its own ProjectMemory and a Workspace-like scope; anything
an experiment writes stays inside the sandbox and is recorded for
cleanup. Security rule: no code from the sandbox is ever executed in the
live runtime; promotion only restores reviewed config snapshots.
"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

from ..memory.store import now


class IsolatedExperiment:
    """A disposable workspace for evaluating a proposed improvement."""

    def __init__(self, memory, proposal_id: str, root: Path | None = None):
        self.memory = memory
        self.proposal_id = proposal_id
        safe_id = proposal_id.replace("/", "_").replace("\\", "_")
        if not safe_id or safe_id.startswith("."):
            raise ValueError("Invalid proposal id for experiment path")
        self.experiment_root = (
            Path(root)
            if root
            else Path(memory.root) / ".pi2x" / "experiments" / safe_id
        )
        # Containment: refuse roots outside the workspace state dir.
        resolved_root = self.experiment_root.resolve()
        state_root = (Path(memory.root) / ".pi2x").resolve()
        if state_root not in resolved_root.parents:
            raise ValueError("Experiment root must stay under .pi2x/experiments")

    def setup(self) -> Path:
        if self.experiment_root.exists():
            shutil.rmtree(self.experiment_root)
        self.experiment_root.mkdir(parents=True, exist_ok=True)
        experiment_id = f"exp-{uuid.uuid4().hex[:10]}"
        self.memory.store.execute_write(
            """INSERT INTO experiments
               (id, proposal_id, workspace_path, status, started_at,
                finished_at, benchmark_results, cleanup_at)
               VALUES (?,?,?,?,?,NULL,'[]',NULL)""",
            (experiment_id, self.proposal_id,
             str(self.experiment_root), "running", now()),
        )
        self.experiment_id = experiment_id
        return self.experiment_root

    def write_file(self, relative: str, content: str) -> Path:
        if not self.experiment_root.exists():
            raise RuntimeError("Experiment not set up; call setup() first")
        target = (self.experiment_root / relative).resolve()
        root = self.experiment_root.resolve()
        if target != root and root not in target.parents:
            raise ValueError("Experiment writes must stay inside the sandbox")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def finish(self, benchmark_results: list[dict]) -> dict:
        if not getattr(self, "experiment_id", None):
            raise RuntimeError("Experiment not set up")
        self.memory.store.execute_write(
            """UPDATE experiments SET status='finished', finished_at=?,
               benchmark_results=? WHERE id=?""",
            (now(), json.dumps(benchmark_results, ensure_ascii=False)[:60000],
             self.experiment_id),
        )
        return {"experiment_id": self.experiment_id, "status": "finished"}

    def cleanup(self) -> None:
        if self.experiment_root.exists():
            shutil.rmtree(self.experiment_root)
        if getattr(self, "experiment_id", None):
            self.memory.store.execute_write(
                "UPDATE experiments SET cleanup_at=? WHERE id=?",
                (now(), self.experiment_id),
            )
