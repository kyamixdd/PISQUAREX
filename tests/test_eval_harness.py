import json
import os
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_planning_benchmark_self_test_runs_without_provider():
    result=subprocess.run(
        [sys.executable,str(ROOT/"evals"/"run_planning_benchmark.py"),"--self-test"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report=json.loads(result.stdout)
    assert report["mode"] == "harness_self_test"
    assert report["result"] == "PASS"
    assert report["checks"]["missing_expected_role_fails"] is True


def test_planning_benchmark_without_factory_reports_blocked(tmp_path):
    env = os.environ.copy()
    env.pop("PI2X_PROVIDER_FACTORY", None)
    env["PI2X_VSCODE_BRIDGE_CONFIG"] = str(tmp_path / "missing-vscode-bridge.json")
    result = subprocess.run(
        [sys.executable, str(ROOT / "evals" / "run_planning_benchmark.py")],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 2, result.stderr
    report = json.loads(result.stdout)
    assert report["result"] == "BLOCKED"
    assert "provider" in report["blocked_reason"].casefold()


def test_benchmark_cases_reference_registered_roles():
    cases=json.loads((ROOT/"evals"/"planning_cases.json").read_text(encoding="utf-8"))["cases"]
    registry_source=(ROOT/"agents")
    registered={path.stem for path in registry_source.glob("*.md") if path.name not in {"BOSS.md","ENGINEERING_CONSTITUTION.md"}}
    assert len({case["id"] for case in cases}) == len(cases)
    assert all(set(case["expected_agents"]) <= registered for case in cases)
