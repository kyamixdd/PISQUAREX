# Team Architecture and Operating Model

PI²: X is a CLI-first engineering runtime. Its primary user interface is a Textual terminal application; direct CLI commands and an optional MCP adapter expose the same runtime. Principle coordinates the canonical specialist prompts under `agents/`.

## Runtime components

- **TUI:** `src/pi2x/tui.py` provides the monochrome terminal command center, task input, specialist directory/search views, and local diagnostics.
- **CLI:** `src/pi2x/cli/` contains the entry point, command handlers, and output helpers. `pi2x` launches the TUI by default; direct `run`, `agents`, `config`, `session`, `verify`, and `mcp` commands are available.
- **Principle and specialists:** the `agents/BOSS.md` runtime prompt, 62 specialist role prompts, the Engineering Constitution, and operational skills. These files are the source of truth; the VS Code extension does not host or generate agent roles.
- **Registry:** discovers role markdown files and constructs the specialist directory.
- **Core:** `src/pi2x/core/` contains the engine, orchestration facade, task records, and verification ledger. It plans requirement-tagged work, validates dependencies, runs eligible tasks, records checkpoints, and routes bounded recovery.
- **Providers:** `src/pi2x/providers/` contains provider contracts and adapters. Provider selection is explicit; credentials and model selection are not inherited from another application.
- **Workspace:** `src/pi2x/workspace/` contains project-scoped file operations guarded by configuration and explicit process consent.
- **Memory:** `src/pi2x/memory/` contains the local project journal and resumable checkpoints.
- **Verification:** `src/pi2x/core/verification.py` models independent evidence states; agent-reported completion is not a release pass.
- **MCP:** optional protocol adapter exposing workflow and workspace tools to MCP-compatible hosts.
- **Desktop adapter:** optional, separately consent-gated local GUI interaction for visual testing.

## Delivery stages

1. Intake and baseline inspection.
2. Requirement ledger and observable acceptance criteria.
3. Architecture and dependency-aware task graph.
4. Specialist execution with requirement-tagged file writes.
5. Automated tests, builds, and static checks.
6. Independent review after implementation and initial checks.
7. Resolve in-scope review findings and re-run affected verification.
8. Evidence-based final verification.
9. Human release decision.

## Task and verification rules

Specialist roles are capabilities selected for a task, not always-running processes. Principle selects relevant roles and creates dependency-aware work packages. Independent work may run concurrently only when declared file ownership does not overlap.

Tasks with overlapping declared file paths are serialized. Dependencies must reference known task IDs; cycles are rejected. Concurrency, plan size, tool rounds, and recovery attempts are bounded by configuration and runtime caps. Code-change plans require tests and independent review when quality gates are enabled.

Agent-reported completion is not acceptance verification. The runtime must retain `NOT_VERIFIED` until a human or separate verifier confirms objective evidence.

## TUI scope

The TUI is a terminal interface, not a graphical desktop application. Its current menu includes workflow entry, specialist browsing/search/filtering, role-category views, local configuration display, and basic diagnostics. It does not currently provide a complete settings editor, live performance dashboard, visual workflow graph, or arbitrary interactive project file browser.

## Desktop and visual testing

The optional desktop adapter is a CLI runtime capability, not a graphical PI²: X application. It requires `extended-execution` permission and separate local GUI consent. It supports launching executables, bounded pointer/keyboard actions, screenshots, Windows window enumeration, and process exit/crash status. The optional Playwright adapter runs headless browser workflows with locator actions, readiness waits, page assertions, responsive viewports, screenshots, and console/network diagnostics. Browser automation is disabled by default; targets are loopback-only unless network access and specific browser origins are configured. Neither adapter is an OS sandbox, and screenshots do not prove application correctness without assertions.

## VS Code model bridge

The optional `vscode-extension/` package exposes models provided through the VS Code Language Model API to the Python provider interface. It binds to loopback and uses a random bearer token. It supplies model access only: workflow planning, specialist execution, permissions, memory, and verification remain in the PI²: X CLI runtime. The bridge does not import provider credentials or create IDE-native agent profiles.
