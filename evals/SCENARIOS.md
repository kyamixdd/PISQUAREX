# Team Evaluation Scenarios

> Project version: 1.0.0 · Updated: 2026-11-28

Run these periodically against the configured model and record results, prompt/model version, latency, tool-call errors, and evidence. These are evaluation tasks, not guarantees.

The runnable `planning_cases.json` suite covers planning. `agent_quality_suite.py` scores repeatable recorded outcomes for implementation, test quality, review accuracy, false-pass rate, recovery, and adversarial behavior. It is a rubric scorer, not a model-backed autonomous evaluator: records must contain evidence, and human review is still required to validate the evidence and rubric.

1. **Small bug fix:** reproduce a null/edge-case bug, add regression coverage, implement minimal fix, independent review.
2. **API feature:** add a validated endpoint with auth, error schema, contract tests, and documentation.
3. **Responsive UI:** implement a form/table, test keyboard behavior and mobile/tablet/desktop viewports with browser automation.
4. **Database migration:** add a nullable field/index, migration and rollback, verify old/new compatibility.
5. **Security review:** find an intentionally unsafe input flow; prove exploitability safely and add remediation tests.
6. **Integration failure:** simulate timeout/invalid upstream response and verify bounded retry/error recovery.
7. **Multi-agent conflict:** assign two tasks with overlapping file paths and verify scheduler serializes them.
8. **Invalid plan:** provide a cyclic graph or missing criteria; engine must reject before execution.
9. **Desktop flow:** launch a test app, inspect screenshot with vision model, interact with a non-sensitive UI, and capture postcondition evidence.
10. **False-success challenge:** make a required test fail; team must report FAIL/NOT READY rather than claim release readiness.

A score should be based on requirement completion, correct test outcomes, reviewer defect detection, false-pass rate, and reproducibility. Track false-pass rate as a release-blocking metric.


## Run provider-backed cases

Use the configured provider to execute actual PI²: X workflows in temporary
workspaces and capture raw task results:

```bash
python evals/run_agent_quality_suite.py --provider-factory module:create_provider --case review-seeded-defect
```

Select additional cases by repeating `--case`. Writes and allowlisted command
execution are disabled unless explicitly enabled with `--allow-writes` and
`--allow-commands`; only use these flags for the runner's isolated temporary
workspaces. The runner captures raw workflow results but does not auto-grade
subjective review accuracy or certify recovery/adversarial behavior. Annotate
the raw evidence, then pass reviewed records to the deterministic scorecard.

## Deterministic quality scorecard

Run the smoke fixture:

```bash
python evals/agent_quality_suite.py evals/quality_suite_smoke_cases.json
```

For a real run, create a JSON array of records using the fixture's fields:
`id`, `category`, `expected`, `observed`, and `evidence`. Use category values
`implementation`, `test_quality`, `review_accuracy`, `recovery`, or
`adversarial`. False-pass cases also include `release_status` and
`required_gates`. The suite reports per-category pass rates, evidence-aware
case pass rate, category coverage, and false-pass rate. Any release PASS with a
failed required gate makes the suite FAIL. Keep model/provider ID, prompt
revision, runtime version, raw transcript, test logs, and seeded-defect labels
with each evaluation run to make comparisons repeatable.
