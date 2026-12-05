# PI2X Project Analysis

**Assessment date:** 2026-12-05
**Scope:** Repository architecture, workflows, platform setup, security controls, CI, and available local verification.

## Executive Summary

PI2X is a Python 3.11+ CLI/TUI engineering workflow runtime with 62 specialist prompts, provider adapters, project memory, optional MCP integrations, and guarded workspace/process tools. Its package layout and CI span Windows, macOS, and Linux. The Windows installer is native PowerShell; this checkout now also includes a macOS per-user Bash installer. The current local macOS checks are green: 302 tests passed and 5 optional browser/platform cases skipped on each supported runtime from Python 3.11 through 3.14, the separate browser suite passed 15 tests, Ruff and compilation passed, evaluation smoke tests passed, and the wheel/source build was reproducible. Cross-platform release certification still requires successful CI results for the configured matrix.

The runtime has meaningful consent and path controls, but it is not an OS sandbox. A model-backed analysis also depends on the selected provider honoring tool-use instructions: in this session, PI2X returned generic direct answers without repository evidence, and one workflow ended partial with checks reported as assumed. Treat model completion messages as claims, not verification.

## Architecture

- **Package and entry points:** `pi2x-coding-team` requires Python `>=3.11`, with `pi2x` and `pi2x-tui` commands. Runtime dependencies are MCP and Textual; development, browser, desktop, and MCP-client dependencies are optional extras. See [pyproject.toml](../pyproject.toml).
- **Runtime:** `src/pi2x/` separates CLI commands, core orchestration, providers, workspace operations, memory, lifecycle, evolution, MCP, browser support, GUI automation, and the Textual TUI. The runtime loads agent prompts and configuration from the packaged `agents/` and `config/` data. See [Project Structure](PROJECT_STRUCTURE.md) and [README](../README.md).
- **Specialists:** The canonical roster and operational skills live in `agents/`; the runtime discovers these prompts rather than relying on IDE-generated copies. The installed CLI listed 62 specialists in the local smoke check.
- **Integrations:** The VS Code bridge provides models exposed through the VS Code Language Model API. MCP server and external MCP client support are optional and have separate configuration and permission gates. See [Provider Configuration](PROVIDERS.md) and [Configuration](CONFIGURATION.md).

## Workflows

The primary interface is the Textual TUI. The CLI also supports direct task runs, agent inspection, provider selection, configuration and session inspection, verification, and the MCP server. A workflow combines a provider, agent registry, workspace, memory, and execution/verification logic. The workspace API supplies file listing, reading, search, guarded writes with backups, command validation, and managed process operations. See [CLI Reference](CLI_REFERENCE.md), [server.py](../src/pi2x/server.py), and [workspace implementation](../src/pi2x/workspace/__init__.py).

The package supports provider-backed work through either an OpenAI Chat Completions-compatible adapter or the VS Code bridge. Without a configured provider, local inspection commands and agent listing remain available, but model-backed analysis and implementation do not. See [Provider Configuration](PROVIDERS.md).

## Platform Support

- **Python:** Package metadata sets a minimum of 3.11. CI targets Python 3.11–3.14 on Ubuntu, Windows, and macOS; CI configuration indicates intended coverage, not a pass by itself. See [CI workflow](../.github/workflows/ci.yml) and [Development Guide](DEVELOPMENT.md).
- **Windows:** The repository retains `.cmd` entry points and PowerShell per-user setup/uninstall scripts. A separate PowerShell/.NET Framework process builds the Windows setup executable. See [Windows installer](../scripts/setup_windows.ps1) and [Installation Guide](INSTALLATION.md).
- **macOS:** `Install-pi2x.sh` installs into `~/.local/share/pi2x`, creates a `~/.local/bin/pi2x` link, smoke-checks the CLI, and installs the bundled VS Code extension when its CLI is available. `Uninstall-pi2x.sh` removes the per-user CLI installation while leaving the extension and PATH entry in place. Optional desktop automation may require macOS Accessibility and Screen Recording permissions. See [macOS installer](../Install-pi2x.sh) and [Installation Guide](INSTALLATION.md).
- **Local verification:** On this Mac with Python 3.15.2, the CLI install, 62-agent listing, VS Code bridge install, browser setup, compilation, and reproducible wheel/source build succeeded. Python 3.15 is outside the configured CI matrix, so this is useful evidence but not a declared compatibility target.

## Security Boundaries

The default team configuration disables writes and sets permission level to `read-only`. Writes require project configuration plus process-level enablement and consent; command execution, desktop automation, browser automation, and MCP operations have separate gates. The workspace resolves paths against its configured root, filters selected sensitive filenames, and starts commands with `shell=False` after allowlist and shell-operator checks. Decisions are appended to `.pi2x/audit.jsonl`. See [team.toml](../config/team.toml), [Security Policy](../SECURITY.md), [permission manager](../src/pi2x/security.py), and [workspace implementation](../src/pi2x/workspace/__init__.py).

These are application-level controls, not isolation from the operating system. In particular, allowed Python/build/test commands can execute project code with the PI2X process's OS permissions; filename filtering is not comprehensive secret detection; and allowed project code can access the network unless the host environment prevents it. Use a disposable worktree/account or OS-level sandbox for untrusted projects. See [Security Policy](../SECURITY.md).

## Findings and Risks

1. **Cross-platform certification remains pending.** The local macOS full suite passed 302 tests with 5 optional skips on each supported Python 3.11–3.14 runtime. GitHub Actions is still required to confirm Ubuntu and Windows matrix cells. See [Testing](TESTING.md) and [Development](DEVELOPMENT.md).
2. **Analysis output can lack evidence.** The direct PI2X report returned in this session cited file names but admitted it had not inspected file contents. A later tool-oriented workflow ended `partial` and included assumed verification claims. The runtime's direct-chat path offers read-only workspace tools, but a response is not independently verified merely because the model reports completion. See [engine direct-chat path](../src/pi2x/core/engine.py) and [Verification Protocol](VERIFICATION_PROTOCOL.md).
3. **Python 3.15 is not in CI.** The declared minimum is open-ended (`>=3.11`), while CI stops at 3.14. The local 3.15.2 run passed most tests, but does not replace a supported-version CI job. See [pyproject.toml](../pyproject.toml) and [CI workflow](../.github/workflows/ci.yml).
4. **Browser CI is Linux-only.** Browser tests have a dedicated Ubuntu job; the OS/Python matrix does not install browser extras or run browser E2E tests on macOS or Windows. This leaves platform-specific browser behavior less covered. See [CI workflow](../.github/workflows/ci.yml).
5. **Optional GUI behavior is not uniform across operating systems.** Window enumeration is explicitly Windows-only; desktop automation elsewhere depends on GUI libraries and OS permissions. Do not interpret the shared desktop API as feature parity across macOS and Windows. See [Desktop Testing](DESKTOP_TESTING.md) and [gui.py](../src/pi2x/gui.py).

## Prioritized Recommendations

1. Require successful CI results across the supported OS/Python matrix before treating the release as cross-platform verified.
2. Add an analysis quality gate requiring file/tool evidence for repository-specific claims; mark unverified direct responses as unverified rather than complete.
3. Decide whether Python 3.15 is supported: add it to CI if so, or document/test a bounded version range if not.
4. Add a macOS browser CI job (and Windows only if that platform is a supported browser target); keep desktop GUI tests separate from headless CI.
5. Add a CI smoke test for the macOS installer and its uninstall path using a temporary home/bin directory, without touching developer user state.
6. Keep OS-level isolation guidance prominent for untrusted code; consent gates and allowlists do not sandbox execution.

## Method and Limitations

This report is grounded in repository source, configuration, CI, and documentation inspection plus the local command/test/build results above. PI2X CLI analysis was attempted in read-only mode, but its direct response was generic and not evidence-grounded; tool-oriented attempts either failed at the provider bridge or returned a partial workflow. Accordingly, the CLI's unsupported recommendations are not treated as findings here. Windows behavior was not run locally; Windows support conclusions are based on its scripts, documentation, and CI configuration. CI configuration itself is not evidence that a job passed.