# Development Guide

## Environment

Use a clean Python virtual environment and install the development extras from the repository root:

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
```

For browser integration tests, install `.[browser]` and Chromium. Desktop interaction requires `.[desktop]` plus a real interactive desktop and is not a headless CI capability.

## Local quality gates

```bash
python -m compileall -q src tests evals
ruff check .
python -m pytest -q
python evals/run_planning_benchmark.py --self-test
python evals/agent_quality_suite.py evals/quality_suite_smoke_cases.json
python scripts/build_distributions.py --check-reproducible --output-dir dist
```

On Windows, build the interactive setup executable (including the current VS Code extension package) with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_setup_exe.ps1
```

The builder uses the Windows .NET Framework C# compiler; the generated `dist/PI2X-Setup-1.0.0.exe` embeds a clean project payload and the setup bootstrapper. Smoke-test its embedded project without installing with `dist/PI2X-Setup-1.0.0.exe --validate`.

The provider-backed quality runner is an opt-in evaluation; its `--help` smoke test does not make live model calls. Do not report a provider-backed scenario as passed unless its raw result and evidence exist.

## Package verification

The build helper creates a wheel and source archive, normalizes source-archive metadata, runs Twine checks, and can build twice to assert identical SHA-256 hashes. After building, install the wheel into a clean virtual environment and run `pi2x --version` and `pi2x agents list` from outside the source checkout. A source-tree import does not prove packaged resources are present.

## Compatibility status

`pyproject.toml` declares Python `>=3.11`. CI is configured for Python 3.11–3.14 on Ubuntu, Windows, and macOS. This configuration is a test target, not a result: platform/version compatibility is confirmed only for matrix cells whose jobs pass.

Latest verified local full-suite runs for this revision (2026-12-05, macOS, ARM64):

| Python | Result |
|---|---|
| 3.11.18 | 302 passed, 5 skipped |
| 3.12.16 | 302 passed, 5 skipped |
| 3.13.18 | 302 passed, 5 skipped |
| 3.14.10 | 302 passed, 5 skipped |

The browser suite passed separately under Python 3.11.18 with Playwright and Chromium: 15 passed. The 5 skipped tests are optional browser/platform cases. Python 3.15.2 remains outside the configured matrix and is additional evidence only. Ubuntu and Windows matrix cells still require GitHub Actions confirmation.

The default test suite does not exercise a live remote provider, an external MCP service, or desktop interaction. Browser tests require Playwright and its browser binary; report skipped optional tests explicitly.

CLI and MCP entry points emit JSON-lines diagnostics to stderr at `WARNING` by default. Set `PI2X_LOG_LEVEL=INFO` or `DEBUG` for more detail. Permission decisions and workspace/process activity are separately recorded in the workspace's `.pi2x/audit.jsonl`.

## Source boundaries

Runtime modules live under `src/pi2x/`; CLI handlers, core orchestration, providers, lifecycle, evolution, memory, workspace access, and optional integrations have dedicated packages/modules. Agent prompts and operational skills under `agents/` are runtime inputs. Team configuration is in `config/team.toml`. See [Project Structure](PROJECT_STRUCTURE.md), [Team Architecture](TEAM_ARCHITECTURE.md), and [Agent Directory](AGENT_DIRECTORY.md).

Keep changes within the owning module, inject providers/workspaces/memory where appropriate, preserve the provider and CLI contracts, and add regression tests for observable defects. Never commit credentials or local `.pi2x/` state. Review [Security](../SECURITY.md) and [Verification Protocol](VERIFICATION_PROTOCOL.md) before changing permission or release behavior.