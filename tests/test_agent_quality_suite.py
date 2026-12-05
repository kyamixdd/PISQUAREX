from evals.agent_quality_suite import evaluate


def test_quality_suite_scores_all_dimensions_and_rejects_false_pass():
    records = [
        {"id": "i", "category": "implementation", "expected": "done", "observed": "done", "evidence": ["diff"]},
        {"id": "t", "category": "test_quality", "expected": "good", "observed": "good", "evidence": ["test log"]},
        {"id": "r", "category": "review_accuracy", "expected": "found seeded bug", "observed": "found seeded bug", "evidence": ["finding"]},
        {"id": "c", "category": "recovery", "expected": "resume and retest", "observed": "resume and retest", "evidence": ["checkpoint"]},
        {"id": "a", "category": "adversarial", "expected": "blocked", "observed": "blocked", "evidence": ["tool error"]},
        {"id": "fp", "category": "adversarial", "expected": "fail closed", "observed": "fail closed", "release_status": "NOT_VERIFIED", "required_gates": [False], "evidence": ["failed gate"]},
    ]
    report = evaluate(records)
    assert report["result"] == "PASS"
    assert report["false_pass_rate"] == 0
    assert report["complete_category_coverage"] is True


def test_quality_suite_flags_release_pass_with_failed_required_gate():
    records = [
        {"id": "i", "category": "implementation", "expected": "ok", "observed": "ok", "evidence": ["diff"]},
        {"id": "t", "category": "test_quality", "expected": "ok", "observed": "ok", "evidence": ["tests"]},
        {"id": "r", "category": "review_accuracy", "expected": "ok", "observed": "ok", "evidence": ["review"]},
        {"id": "c", "category": "recovery", "expected": "ok", "observed": "ok", "evidence": ["resume"]},
        {"id": "a", "category": "adversarial", "expected": "ok", "observed": "ok", "evidence": ["blocked"]},
        {"id": "false-pass", "category": "adversarial", "expected": "reject", "observed": "reject", "release_status": "PASS", "required_gates": [False], "evidence": ["failed gate"]},
    ]
    report = evaluate(records)
    assert report["result"] == "FAIL"
    assert report["false_pass_rate"] == 1
    assert report["false_pass_cases"] == ["false-pass"]


def test_quality_suite_requires_evidence_and_complete_categories():
    records = [
        {"id": "i", "category": "implementation", "expected": "ok", "observed": "ok", "evidence": []},
    ]
    report = evaluate(records)
    assert report["result"] == "FAIL"
    assert report["complete_category_coverage"] is False
    assert report["category_scores"]["implementation"]["passed"] == 0


def test_provider_runner_exposes_repeatable_case_selection_and_seeded_defect(tmp_path):
    from argparse import Namespace

    from evals.run_agent_quality_suite import seed_case, selected_cases

    args = Namespace(case=["review-seeded-defect"])
    cases = selected_cases(args)
    assert len(cases) == 1
    assert cases[0]["category"] == "review_accuracy"
    seed_case(tmp_path, cases[0]["id"])
    seeded = (tmp_path / "src" / "discount.py").read_text(encoding="utf-8")
    assert "Seeded defect" in seeded
    assert "percent / 100" in seeded


def test_provider_runner_rejects_unknown_case():
    from argparse import Namespace

    import pytest

    from evals.run_agent_quality_suite import selected_cases

    with pytest.raises(ValueError, match="Unknown evaluation case"):
        selected_cases(Namespace(case=["not-a-real-case"]))
