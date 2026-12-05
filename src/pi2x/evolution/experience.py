"""Experience and Knowledge Engine (Engine #2).

Records meaningful engineering experiences — objectives, plans, decisions,
tool usage, outcomes, errors, repairs, verification evidence, cost, and
duration — as durable work-history records, and extracts reusable lessons.
"""
from __future__ import annotations

import json
import logging
import time

_LOGGER = logging.getLogger(__name__)


class ExperienceRecorder:
    """Writes work-history rows and failure lessons via ProjectMemory.

    Never raises into the workflow: recording failures are swallowed and
    logged so memory problems cannot break task execution.
    """

    def __init__(self, memory):
        self.memory = memory

    def record_workflow_start(self, session_id: str, objective: str) -> str | None:
        try:
            return self.memory.record_work_history({
                "session_id": session_id,
                "task_id": "workflow",
                "agent_id": "boss",
                "objective": objective,
                "outcome": "NOT_VERIFIED",
                "created_at": time.time(),
            })
        except Exception:
            _LOGGER.exception("Failed to record workflow start experience")
            return None

    def record_workflow_end(
        self, session_id: str, status: str, failed: dict, duration_s: float,
    ) -> None:
        try:
            outcome = {
                "awaiting_verification": "NOT_VERIFIED",
                "partial": "INTERRUPTED" if failed else "NOT_VERIFIED",
            }.get(status, "NOT_VERIFIED")
            if failed:
                outcome = "FAILED"
            self.memory.record_work_history({
                "session_id": session_id,
                "task_id": "workflow",
                "agent_id": "boss",
                "objective": f"workflow completion ({status})",
                "outcome": outcome,
                "errors": json.dumps(failed, ensure_ascii=False)[:2000],
                "duration_s": duration_s,
                "created_at": time.time(),
            })
        except Exception:
            _LOGGER.exception("Failed to record workflow completion experience")

    def record_task(
        self,
        session_id: str,
        task: dict,
        agent_id: str,
        overall_status: str,
        evidence: list[dict],
        tool_calls: int,
        duration_s: float,
        files_changed: list[str] | None = None,
        errors: str = "",
        recovery_used: bool = False,
        usage: dict | None = None,
    ) -> str | None:
        """Record one task's experience. Agent-reported PASS maps to
        NOT_VERIFIED: agent claims are not independent verification. Only
        run_command-backed evidence upgrades the outcome to
        PARTIALLY_VERIFIED."""
        try:
            has_command_evidence = any(
                e.get("tool") == "run_command" for e in evidence or []
            )
            if overall_status == "PASS":
                outcome = (
                    "PARTIALLY_VERIFIED" if has_command_evidence else "NOT_VERIFIED"
                )
            elif overall_status in {"FAIL", "BLOCKED", "INCOMPLETE"}:
                outcome = "FAILED" if overall_status == "FAIL" else "NOT_VERIFIED"
            else:
                outcome = "NOT_VERIFIED"
            usage = usage or {}
            return self.memory.record_work_history({
                "session_id": session_id,
                "task_id": task.get("id", ""),
                "agent_id": agent_id,
                "requirement_ids": task.get("requirement_ids", []),
                "objective": f"{task.get('title','')}: {task.get('description','')}"[:2000],
                "outcome": outcome,
                "overall_status": overall_status,
                "tool_usage": [{"tool": e.get("tool", "")} for e in evidence or []][-24:],
                "evidence": evidence or [],
                "errors": errors[:2000],
                "files_changed": files_changed or [],
                "project_id": str(task.get("project_id", "")),
                "initial_findings": str(task.get("initial_findings", ""))[:2000],
                "decisions": str(task.get("decisions", ""))[:2000],
                "successful_approaches": str(task.get("successful_approaches", ""))[:2000],
                "failed_approaches": str(task.get("failed_approaches", ""))[:2000],
                "duration_s": duration_s,
                "model": usage.get("model", ""),
                "tokens_in": usage.get("tokens_in", 0),
                "tokens_out": usage.get("tokens_out", 0),
                "cost_usd": usage.get("cost_usd", 0.0),
                "created_at": time.time(),
            })
        except Exception:
            _LOGGER.exception("Failed to record task experience")
            return None

    def record_failure_lesson(
        self, task_id: str, agent_id: str, reason: str,
    ) -> None:
        try:
            self.memory.remember(
                f"Task {task_id} by {agent_id} failed/blocked: {reason[:800]}",
                category="failure", importance=4, tags=[agent_id, task_id],
                source="experience-engine", agent_id=agent_id,
                status="unverified",
            )
        except Exception:
            _LOGGER.exception("Failed to record task failure lesson")

    def record_model_call(
        self, model: str, purpose: str, session_id: str | None,
        latency_s: float, usage: dict | None, delegate: str = "",
    ) -> None:
        try:
            usage = usage or {}
            tokens_in = int(usage.get("prompt_tokens", 0) or 0)
            tokens_out = int(usage.get("completion_tokens", 0) or 0)
            cost_present = usage.get("cost_usd") is not None
            cost = float(usage.get("cost_usd", 0) or 0)
            estimated = not cost_present
            self.memory.record_model_call(
                model=model, purpose=purpose, session_id=session_id,
                tokens_in=tokens_in, tokens_out=tokens_out,
                latency_s=latency_s, cost_usd=cost,
                usage_estimated=estimated, delegate=delegate,
            )
        except Exception:
            _LOGGER.exception("Failed to record model call experience")

    def extract_lessons(self, session_id: str | None = None, limit: int = 50) -> list[dict]:
        """Summarize recurring failure patterns from work history.

        A successful outcome is not proof the strategy was optimal; lessons
        weight failures and non-verified results heavily.
        """
        rows = self.memory.work_history(session_id=session_id, limit=limit)
        lessons = []
        for row in rows:
            if row["outcome"] in {"FAILED", "INTERRUPTED"} or row["errors"]:
                lessons.append({
                    "task_id": row["task_id"],
                    "agent_id": row["agent_id"],
                    "outcome": row["outcome"],
                    "errors": row["errors"],
                    "lessons": row["lessons"],
                })
        return lessons
