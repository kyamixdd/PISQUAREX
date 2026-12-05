"""Performance Evaluation Engine (Engine #3).

Versioned benchmark suite: deterministic tests run WITHOUT a provider
(first-class, CI-safe); provider-backed runs are optional. Results are
stored per run and compared against a stored baseline; regressions mark
the run FAILED so promotion gates refuse them.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from ..memory.store import now


@dataclass
class BenchmarkCase:
    id: str
    name: str
    expected: Any
    test_func: Any  # callable(memory) -> dict with 'observed' key


@dataclass
class BenchmarkResult:
    benchmark_id: str
    run_id: str = ""
    scores: dict[str, Any] = field(default_factory=dict)
    passed: int = 0
    total: int = 0
    overall: float = 0.0
    vs_baseline_delta: float = 0.0
    regression: bool = False


def _selftest_cases(memory) -> list[BenchmarkCase]:
    return [
        BenchmarkCase(
            id="ST-001", name="store_integrity", expected="ok",
            test_func=lambda: {
                "observed": "ok" if memory.store.integrity_check() == "ok" else "fail"
            },
        ),
        BenchmarkCase(
            id="ST-002", name="checkpoint_roundtrip", expected="ok",
            test_func=lambda: _probe_checkpoint(memory),
        ),
        BenchmarkCase(
            id="ST-003", name="retrieval_no_false_positives", expected="ok",
            test_func=lambda: {
                "observed": (
                    "ok" if memory.retrieve("zzz-no-match-query-xyz") == [] else "fail"
                )
            },
        ),
        BenchmarkCase(
            id="ST-004", name="retrieval_finds_known_note", expected="ok",
            test_func=lambda: _probe_retrieval(memory),
        ),
        BenchmarkCase(
            id="ST-005", name="proposal_lifecycle", expected="ok",
            test_func=lambda: _probe_proposal(memory),
        ),
        BenchmarkCase(
            id="ST-006", name="agent_metrics", expected="ok",
            test_func=lambda: _probe_metrics(memory),
        ),
        BenchmarkCase(
            id="ST-007", name="model_usage_ledger", expected="ok",
            test_func=lambda: _probe_model_usage(memory),
        ),
        BenchmarkCase(
            id="ST-008", name="work_history", expected="ok",
            test_func=lambda: _probe_work_history(memory),
        ),
    ]


def _probe_retrieval(memory) -> dict:
    marker = "pi2x-benchmark-selftest-probe"
    memory.remember(f"Unique benchmark marker {marker}", category="note")
    hits = memory.retrieve(marker, limit=3)
    return {"observed": "ok" if hits else "fail"}


def _probe_proposal(memory) -> dict:
    from .proposals import ProposalManager

    manager = ProposalManager(memory)
    proposal_id = manager.create(
        "Benchmark proposal", "memory_retrieval", "Verify proposal lifecycle",
        baseline_ref="selftest:v1", rollback_ref="selftest:snapshot",
    )
    manager.transition(proposal_id, "experimenting")
    manager.transition(proposal_id, "rejected")
    state = manager.get(proposal_id)["state"]
    return {"observed": "ok" if state == "rejected" else "fail"}


def _probe_metrics(memory) -> dict:
    from .metrics import AgentMetricsStore

    metrics = AgentMetricsStore(memory)
    metrics.record_task_result("benchmark_agent", "PASS", 1, 0, 0.01)
    snapshot = metrics.snapshot("benchmark_agent")
    observed = snapshot.get("benchmark_agent", {}).get("pass_rate")
    return {"observed": "ok" if observed == 1.0 else "fail"}


def _probe_model_usage(memory) -> dict:
    call_id = memory.record_model_call(
        "benchmark-model", purpose="benchmark", tokens_in=10,
        tokens_out=5, latency_s=0.01, usage_estimated=True,
    )
    summary = memory.model_usage_summary()
    observed = any(row["model"] == "benchmark-model" for row in summary)
    return {"observed": "ok" if call_id and observed else "fail"}


def _probe_work_history(memory) -> dict:
    entry_id = memory.record_work_history({
        "session_id": "benchmark-session",
        "task_id": "benchmark-task",
        "agent_id": "benchmark_agent",
        "objective": "verify work-history persistence",
        "outcome": "VERIFIED",
    })
    rows = memory.work_history(session_id="benchmark-session")
    return {"observed": "ok" if entry_id and rows else "fail"}


def _probe_checkpoint(memory) -> dict:
    memory.checkpoint("selftest-bench", {"probe": 1})
    resumed = memory.resume("selftest-bench")
    return {"observed": "ok" if resumed == {"probe": 1} else "fail"}


class BenchmarkRunner:
    def __init__(self, memory, provider=None):
        self.memory = memory
        self.provider = provider

    def run(self, benchmark_name: str = "selftest") -> BenchmarkResult:
        if benchmark_name != "selftest":
            raise KeyError(
                f"Unknown benchmark: {benchmark_name}. "
                "Only 'selftest' (deterministic, no provider) is built in; "
                "provider-backed suites live in evals/."
            )
        cases = _selftest_cases(self.memory)
        bench_id = self._ensure_registered("selftest", "v1", len(cases))
        scores: dict[str, Any] = {}
        passed = 0
        for case in cases:
            try:
                observed = case.test_func().get("observed")
            except Exception as exc:  # noqa: BLE001
                observed = f"error: {exc}"
            ok = observed == case.expected
            scores[case.id] = {
                "name": case.name, "expected": case.expected,
                "observed": str(observed)[:200], "passed": ok,
            }
            if ok:
                passed += 1
        total = len(cases)
        overall = round(passed / total, 4) if total else 0.0
        delta, regression = self._compare_to_baseline(overall)
        run_id = uuid.uuid4().hex[:12]
        self.memory.store.execute_write(
            """INSERT INTO benchmark_runs
               (id, benchmark_id, config_version, scores, overall, passed,
                vs_baseline_delta, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                run_id, bench_id, "", json.dumps(scores, ensure_ascii=False),
                overall, passed, delta, now(),
            ),
        )
        return BenchmarkResult(
            benchmark_id=bench_id, run_id=run_id, scores=scores, passed=passed,
            total=total, overall=overall,
            vs_baseline_delta=delta, regression=regression,
        )

    def _ensure_registered(self, name: str, version: str, case_count: int) -> str:
        bench_id = f"{name}:{version}"
        existing = self.memory.store.execute(
            "SELECT id FROM benchmarks WHERE id=?", (bench_id,)
        )
        if not existing:
            self.memory.store.execute_write(
                """INSERT INTO benchmarks (id, name, version, case_count, created_at)
                   VALUES (?,?,?,?,?)""",
                (bench_id, name, version, case_count, now()),
            )
        return bench_id

    def _compare_to_baseline(self, overall: float) -> tuple[float, bool]:
        baseline_raw = self.memory.store.get_meta("benchmark_baseline:selftest")
        if baseline_raw is None:
            return 0.0, False
        baseline = float(baseline_raw)
        delta = round(overall - baseline, 4)
        return delta, delta < 0

    def set_baseline(self, run_id: str | None = None) -> float:
        if run_id is None:
            rows = self.memory.store.execute(
                """SELECT r.overall, r.passed, b.case_count
                   FROM benchmark_runs r JOIN benchmarks b ON b.id=r.benchmark_id
                   WHERE r.benchmark_id='selftest:v1'
                   ORDER BY r.created_at DESC LIMIT 1"""
            )
            if not rows:
                raise ValueError("No selftest benchmark runs recorded; run one first")
            row = rows[0]
        else:
            rows = self.memory.store.execute(
                """SELECT r.overall, r.passed, b.case_count
                   FROM benchmark_runs r JOIN benchmarks b ON b.id=r.benchmark_id
                   WHERE r.id=? AND r.benchmark_id='selftest:v1'""",
                (run_id,),
            )
            if not rows:
                raise KeyError(f"Selftest benchmark run not found: {run_id}")
            row = rows[0]
        if int(row["passed"]) != int(row["case_count"]):
            raise ValueError("Only fully passing selftest runs can become a baseline")
        overall = float(row["overall"])
        self.memory.store.set_meta("benchmark_baseline:selftest", str(overall))
        return overall
