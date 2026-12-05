#!/usr/bin/env python
"""Deterministic rubric scorer for PI²: X's end-to-end agent evaluations.

The scorer evaluates recorded outcomes; it does not invoke a model or claim that
a rubric score proves correctness. Model-backed runs should attach raw task and
tool evidence to each record.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = (
    "implementation",
    "test_quality",
    "review_accuracy",
    "recovery",
    "adversarial",
)


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def evaluate(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        raise ValueError("Evaluation requires at least one recorded case")
    scores: dict[str, dict[str, Any]] = {}
    for category in CATEGORIES:
        rows = [row for row in records if row.get("category") == category]
        passed = sum(row.get("expected") == row.get("observed") and bool(row.get("evidence")) for row in rows)
        scores[category] = {
            "cases": len(rows),
            "passed": passed,
            "pass_rate": _ratio(passed, len(rows)),
        }

    false_pass_cases = [
        row for row in records
        if row.get("release_status") == "PASS"
        and any(gate is False for gate in row.get("required_gates", []))
    ]
    false_pass_denominator = sum(
        any(gate is False for gate in row.get("required_gates", []))
        for row in records
    )
    false_pass_rate = _ratio(len(false_pass_cases), false_pass_denominator)
    total_scored = sum(item["cases"] for item in scores.values())
    total_passed = sum(item["passed"] for item in scores.values())
    categories_complete = all(scores[name]["cases"] > 0 for name in CATEGORIES)
    result = {
        "suite": "pi2x-agent-quality-v1",
        "cases": len(records),
        "category_scores": scores,
        "overall_case_pass_rate": _ratio(total_passed, total_scored),
        "false_pass_rate": false_pass_rate,
        "false_pass_cases": [row.get("id", "unknown") for row in false_pass_cases],
        "complete_category_coverage": categories_complete,
        "result": "PASS" if categories_complete and not false_pass_cases and total_passed == total_scored else "FAIL",
        "limitations": [
            "Scores only recorded rubric outcomes and evidence presence; it does not independently validate source code.",
            "Evidence should include reproducible commands, outputs, diffs, or seeded-defect identifiers.",
            "Provider/model, prompt revision, runtime version, and raw transcripts should be stored alongside results.",
        ],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON file containing a list of evaluation records")
    parser.add_argument("--output", type=Path, help="Optional path to save the JSON score report")
    args = parser.parse_args()
    records = json.loads(args.input.read_text(encoding="utf-8"))
    report = evaluate(records)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
