# Automated Testing

## Latest local result

On 2026-12-05, the full suite passed on macOS ARM64 under Python 3.11, 3.12, 3.13, and 3.14: **302 passed and 5 skipped** for every supported matrix runtime. The 5 skips are optional browser/platform cases and do not represent failures in those suites. The Playwright suite passed separately: **15 passed** under Python 3.11.18. This local evidence supplements, but does not replace, GitHub Actions confirmation on Ubuntu and Windows. The earlier 2026-12-03 Windows/Python 3.12 run had 265 passes and 14 failures and is retained as historical baseline evidence in [Development](DEVELOPMENT.md).

## Run locally

Install the development dependencies and run the complete suite:

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check .
python -m compileall -q src tests evals scripts
```

Browser integration requires the optional extra and Chromium:

```bash
python -m pip install -e ".[dev,browser]"
python -m playwright install chromium
PI2X_RUN_BROWSER_INTEGRATION=1 python -m pytest -q tests/test_browser.py tests/e2e
```

The E2E tests use deterministic scripted providers, temporary workspaces, and real tools; they do not call a paid or remote model. The frontend scenario requires Playwright/Chromium and runs only when `PI2X_RUN_BROWSER_INTEGRATION=1` is set. CI sets this in its dedicated browser job; an optional-dependency skip in another job is not evidence that the browser scenario passed.

## Coverage map

| Area | Main regression tests |
|---|---|
| CLI parsing, dispatch, config, sessions, verification | `tests/test_cli.py`, `tests/test_cli_evolution.py` |
| Provider contract, OpenAI-compatible adapter, routing | `tests/test_provider.py`, `tests/test_openai_compatible_provider.py`, `tests/test_routing.py` |
| Agent registry and lifecycle | `tests/test_registry.py`, `tests/test_lifecycle_*.py` |
| Planning, orchestration, recovery, execution budgets | `tests/test_engine_plan.py`, `tests/test_task_recovery.py`, `tests/test_execution_budgets.py` |
| Tool permissions, filesystem, patch/rollback, processes | `tests/test_security_policy.py`, `tests/test_workspace.py`, `tests/test_workspace_write_safety.py` |
| Memory, migrations, session persistence, profile cache | `tests/test_memory*.py`, `tests/test_agent_memory*.py`, `tests/test_project_profile.py` |
| Verification evidence and work history | `tests/test_cli.py`, `tests/test_experience.py`, `tests/test_server.py` |
| Structured logging and redaction | `tests/test_logging_config.py` |
| MCP clients/server lifecycle | `tests/test_mcp_client.py`, `tests/test_server.py` |
| TUI initialization and controls | `tests/test_tui.py` |
| Evaluation/testing subsystem and CLI benchmark lifecycle | `tests/test_benchmark_selftest.py`, `tests/test_cli_evolution.py`, `tests/test_eval_harness.py`, `tests/test_agent_quality_suite.py`; `selftest:v1` has eight deterministic core cases, while provider-backed eval suites remain separate |
| Proposal and isolated-experiment lifecycle | `tests/test_evolution_proposals.py`, `tests/test_cli_evolution.py` |
| Agent metric ranking and reuse | `tests/test_lifecycle_manager.py`, `tests/test_experience.py` |
| Browser adapter and local interaction | `tests/test_browser.py` |
| Scenario A: repair broken Python project | `tests/e2e/test_realistic_workflows.py` |
| Scenario B: implement a feature in an existing project | `tests/e2e/test_realistic_workflows.py` |
| Scenario C: reproduce and repair frontend layout in Chromium | `tests/e2e/test_frontend_repair.py` |
| Scenario D: interrupt, persist, restore, and recover | `tests/e2e/test_realistic_workflows.py` |
| Scenario E: reject unsafe write, emit approval request, and verify audit evidence | `tests/e2e/test_realistic_workflows.py` |

This map describes behavioral coverage, not a line-coverage percentage. Add regression tests for new behavior and every fixed defect; do not lower or remove assertions to make a run green.

## CI result artifacts

The cross-platform CI matrix runs the complete test suite for Python 3.11–3.14 on Ubuntu, Windows, and macOS. Each matrix job uploads its `pytest-results.xml` JUnit report even when tests fail. A dedicated browser job installs Playwright and Chromium and uploads a separate JUnit report for `tests/test_browser.py` and `tests/e2e`.

CI configuration is a test target, not a compatibility result. A platform/version is verified only when its job completes successfully. Record skipped optional tests separately; the browser job must run them without skips.