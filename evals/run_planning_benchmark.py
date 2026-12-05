#!/usr/bin/env python
"""Run a provider-backed planning evaluation; this is not an accuracy benchmark."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tomllib

from pi2x.engine import AgentEngine
from pi2x.provider import ProviderError, load_provider
from pi2x.registry import AgentRegistry
from pi2x.workspace import Workspace


def load_config() -> dict[str, Any]:
    path = ROOT / "config" / "team.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def make_engine(workspace: Workspace, config: dict[str, Any], provider) -> AgentEngine:
    team = config.get("team", {})
    quality = config.get("quality_gates", {})
    workflow = config.get("workflow", {})
    if provider is None:
        raise ProviderError(
            "No chat provider is available. Select an IDE-native agent or pass "
            "--provider-factory module:create_provider."
        )
    registry = AgentRegistry(ROOT / "agents")
    boss_prompt = (ROOT / "agents" / "BOSS.md").read_text(encoding="utf-8")
    return AgentEngine(
        provider,
        registry,
        workspace,
        boss_prompt,
        max_rounds=team.get("max_tool_rounds_per_agent", 12),
        max_plan_tasks=min(int(team.get("max_plan_tasks", 20)), int(quality.get("max_plan_tasks", 20))),
        max_parallel_agents=team.get("max_parallel_agents", 4),
        require_independent_review=quality.get("require_independent_review", workflow.get("require_review", True)),
        require_tests_for_code_changes=quality.get(
            "require_tests_for_code_changes",
            workflow.get("require_tests_for_code_changes", True),
        ),
        stop_on_blocker=workflow.get("stop_on_blocker", True),
    )


def score_plan(plan: dict[str, Any], expected_agents: list[str]) -> dict[str, Any]:
    actual_agents = sorted({task["agent"] for task in plan["tasks"]})
    missing_agents = sorted(set(expected_agents) - set(actual_agents))
    return {
        "plan_validation": "PASS",
        "role_coverage": "PASS" if not missing_agents else "FAIL",
        "expected_agents": expected_agents,
        "actual_agents": actual_agents,
        "missing_agents": missing_agents,
        "requirement_count": len(plan["requirements"]),
        "task_count": len(plan["tasks"]),
    }


def safe_error(error: Exception) -> str:
    message = str(error)
    message = re.sub(
        r"(?i)(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+",
        r"\1\2[REDACTED]",
        message,
    )
    return message[:1000]


def self_test() -> dict[str, Any]:
    plan = {
        "summary": "Self-test plan",
        "requirements": [{
            "id": "REQ-001",
            "statement": "Provide the feature",
            "acceptance_criteria": ["The behavior is covered by a test"],
            "verification": "Run the focused test",
        }],
        "tasks": [
            {
                "id": "T-01",
                "agent": "backend_engineer",
                "title": "Implement behavior",
                "description": "Implement the small behavior",
                "requirement_ids": ["REQ-001"],
                "acceptance_criteria": ["Behavior is implemented"],
                "depends_on": [],
                "files": ["src/example.py"],
                "verification": "Run tests",
            },
            {
                "id": "T-02",
                "agent": "unit_test_engineer",
                "title": "Test behavior",
                "description": "Add a regression test",
                "requirement_ids": ["REQ-001"],
                "acceptance_criteria": ["Regression test passes"],
                "depends_on": ["T-01"],
                "files": ["tests/test_example.py"],
                "verification": "Run the focused test",
            },
            {
                "id": "T-03",
                "agent": "code_reviewer",
                "title": "Review changes",
                "description": "Independently review implementation and tests",
                "requirement_ids": ["REQ-001"],
                "acceptance_criteria": ["Findings are reported"],
                "depends_on": ["T-01", "T-02"],
                "files": [],
                "verification": "Inspect the diff",
            },
        ],
    }
    expected_agents = ["backend_engineer", "unit_test_engineer", "code_reviewer"]
    valid_plan_check = score_plan(plan, expected_agents)
    missing_role_check = score_plan(plan, ["security_engineer"])["role_coverage"] == "FAIL"
    passed = valid_plan_check["role_coverage"] == "PASS" and missing_role_check
    return {
        "mode": "harness_self_test",
        "result": "PASS" if passed else "FAIL",
        "checks": {
            "expected_role_set_passes": valid_plan_check["role_coverage"] == "PASS",
            "missing_expected_role_fails": missing_role_check,
        },
        "scope": "Checks benchmark scoring logic only; no model was called.",
    }


async def run_cases(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    benchmark = json.loads((ROOT / "evals" / "planning_cases.json").read_text(encoding="utf-8"))
    selected = set(args.case or [])
    cases = [case for case in benchmark["cases"] if not selected or case["id"] in selected]
    unknown = selected - {case["id"] for case in benchmark["cases"]}
    if unknown:
        raise ValueError(f"Unknown benchmark case(s): {', '.join(sorted(unknown))}")

    provider_factory = args.provider_factory or os.getenv("PI2X_PROVIDER_FACTORY")
    provider = load_provider(provider_factory)
    if provider is None:
        raise ProviderError(
            "No chat provider is configured for the Python benchmark. "
            "Pass --provider-factory module:create_provider, or use the IDE-native PI²: X Boss agent."
        )
    with tempfile.TemporaryDirectory(prefix="pi2x-planning-eval-") as workspace_dir:
        workspace = Workspace(workspace_dir, write_enabled=False)
        engine = make_engine(workspace, config, provider)
        results = []
        blocked = False
        for case in cases:
            started = time.perf_counter()
            try:
                plan = await engine.plan(case["task"])
                checks = score_plan(plan, case["expected_agents"])
                results.append({
                    "case_id": case["id"],
                    "status": "PASS" if checks["role_coverage"] == "PASS" else "FAIL",
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                    "checks": checks,
                    "plan": plan,
                })
            except ProviderError as exc:
                blocked = True
                results.append({
                    "case_id": case["id"],
                    "status": "BLOCKED",
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                    "error": safe_error(exc),
                })
                break
            except (RuntimeError, ValueError, TypeError, KeyError, AttributeError) as exc:
                results.append({
                    "case_id": case["id"],
                    "status": "FAIL",
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                    "error_type": type(exc).__name__,
                    "error": safe_error(exc),
                })

        finished_ids = {result["case_id"] for result in results}
        for case in cases:
            if case["id"] not in finished_ids:
                results.append({"case_id": case["id"], "status": "NOT_RUN"})

    passed = sum(result["status"] == "PASS" for result in results)
    failed = sum(result["status"] == "FAIL" for result in results)
    attempted = passed + failed
    role_passes = sum(
        result.get("checks", {}).get("role_coverage") == "PASS"
        for result in results
    )
    role_attempts = sum("role_coverage" in result.get("checks", {}) for result in results)
    total = len(results)
    return {
        "benchmark_id": benchmark["benchmark_id"],
        "mode": "provider_planning_evaluation",
        "scope": benchmark["scope"],
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "python_version": sys.version.split()[0],
        "provider_factory": provider_factory,
        "provider_adapter": f"{type(provider).__module__}.{type(provider).__qualname__}",
        "case_count": total,
        "attempted_cases": attempted,
        "passed_cases": passed,
        "failed_cases": failed,
        "blocked_cases": sum(result["status"] == "BLOCKED" for result in results),
        "not_run_cases": sum(result["status"] == "NOT_RUN" for result in results),
        "case_pass_rate_percent": round(100 * passed / attempted, 2) if attempted else None,
        "role_coverage_pass_rate_percent": round(100 * role_passes / role_attempts, 2) if role_attempts else None,
        "result": "BLOCKED" if blocked else ("PASS" if total and passed == total else "FAIL"),
        "limitations": [
            "Measures plan validation and expected specialist-role coverage only.",
            "Does not measure code correctness, test execution, security outcomes, or overall agent accuracy.",
            "Review generated plans and rubric fit manually before interpreting results.",
        ],
        "cases": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", help="Run only this case ID; can be repeated")
    parser.add_argument(
        "--provider-factory",
        help="Import path for an explicitly installed adapter, in module:create_provider form",
    )
    parser.add_argument("--output", type=Path, help="Also write the JSON report to this path")
    parser.add_argument("--self-test", action="store_true", help="Test the scoring logic without calling a model")
    args = parser.parse_args()

    try:
        report = self_test() if args.self_test else asyncio.run(run_cases(args))
    except ProviderError as exc:
        report = {
            "mode": "provider_planning_evaluation",
            "result": "BLOCKED",
            "blocked_reason": safe_error(exc),
            "scope": "No model was called; an explicit provider factory is required for Python benchmark execution.",
        }
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Report written to {args.output}", file=sys.stderr)
    return 0 if report.get("result") == "PASS" else (2 if report.get("result") == "BLOCKED" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
