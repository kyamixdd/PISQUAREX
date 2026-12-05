"""Agent performance metrics (Engine #5 data layer)."""
from __future__ import annotations

from typing import Any


class AgentMetricsStore:
    """Aggregates per-agent performance from work history and tool evidence."""

    def __init__(self, memory):
        self.memory = memory

    def record_task_result(
        self,
        agent_id: str,
        overall_status: str,
        tool_calls: int,
        tool_errors: int,
        duration_s: float,
        tokens_total: int = 0,
        recovery_used: bool = False,
    ) -> None:
        window = _window_start()
        rows = self.memory.store.execute(
            "SELECT * FROM agent_metrics WHERE agent_id=? AND window_start=?",
            (agent_id, window),
        )
        if rows:
            row = rows[0]
            total = row["tasks_total"] + 1
            passed = row["tasks_pass"] + (1 if overall_status == "PASS" else 0)
            self.memory.store.execute_write(
                """UPDATE agent_metrics SET tasks_total=?, tasks_pass=?,
                   recovery_used=recovery_used+?, tool_errors=tool_errors+?,
                   avg_tool_calls=(avg_tool_calls*?+?)/?,
                   avg_duration_s=(avg_duration_s*?+?)/?,
                   tokens_total=tokens_total+?
                   WHERE agent_id=? AND window_start=?""",
                (
                    total, passed, 1 if recovery_used else 0, tool_errors,
                    row["tasks_total"], tool_calls, total,
                    row["tasks_total"], duration_s, total,
                    tokens_total, agent_id, window,
                ),
            )
        else:
            self.memory.store.execute_write(
                """INSERT INTO agent_metrics
                   (agent_id, window_start, tasks_total, tasks_pass,
                    recovery_used, tool_errors, avg_tool_calls,
                    avg_duration_s, tokens_total)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    agent_id, window, 1,
                    1 if overall_status == "PASS" else 0,
                    1 if recovery_used else 0, tool_errors,
                    float(tool_calls), float(duration_s), tokens_total,
                ),
            )

    def snapshot(self, agent_id: str | None = None) -> dict[str, Any]:
        sql = """SELECT agent_id,
                        SUM(tasks_total) tasks_total,
                        SUM(tasks_pass) tasks_pass,
                        SUM(recovery_used) recovery_used,
                        SUM(tool_errors) tool_errors,
                        AVG(avg_tool_calls) avg_tool_calls,
                        AVG(avg_duration_s) avg_duration_s,
                        SUM(tokens_total) tokens_total
                 FROM agent_metrics"""
        params: tuple = ()
        if agent_id:
            sql += " WHERE agent_id=?"
            params = (agent_id,)
        sql += " GROUP BY agent_id ORDER BY tasks_total DESC"
        rows = self.memory.store.execute(sql, params)
        out = {}
        for row in rows:
            total = row["tasks_total"] or 0
            passed = row["tasks_pass"] or 0
            out[row["agent_id"]] = {
                "tasks_total": total,
                "tasks_pass": passed,
                "pass_rate": round(passed / total, 4) if total else None,
                "recovery_used": row["recovery_used"] or 0,
                "tool_errors": row["tool_errors"] or 0,
                "avg_tool_calls": round(row["avg_tool_calls"] or 0, 2),
                "avg_duration_s": round(row["avg_duration_s"] or 0, 2),
                "tokens_total": row["tokens_total"] or 0,
            }
        return out

    def recommend(self, candidate_ids: list[str]) -> list[tuple[str, float]]:
        """Rank candidate agents by pass rate, penalizing recovery usage.

        Agents without metrics score 0.5 (unknown but unbiased) so new roles
        remain selectable.
        """
        snapshot = self.snapshot()
        ranked = []
        for agent_id in candidate_ids:
            stats = snapshot.get(agent_id)
            if not stats or stats["tasks_total"] == 0:
                ranked.append((agent_id, 0.5))
                continue
            score = stats["pass_rate"] or 0.5
            penalty = min(0.2, 0.05 * stats["recovery_used"])
            ranked.append((agent_id, round(max(0.0, score - penalty), 4)))
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked


def _window_start() -> float:
    """Daily aggregation window (UTC midnight)."""
    import time
    return float(int(time.time() // 86400) * 86400)
