# PI²: X Workflow and Responsibility

## Standard delivery flow

1. Principle inspects the selected project and establishes a baseline.
2. The planner creates requirements and observable acceptance criteria.
3. The planner validates specialist IDs and task dependencies against the registered team.
4. Ready tasks run within configured concurrency limits; dependent tasks wait.
5. Specialists use the runtime's workspace tools: list, read, search, preview, write, rollback, memory, and separately consent-gated command or desktop actions.
6. Results are collected with task IDs, requirement IDs, evidence, and explicit failure states.
7. Code-change plans include testing and independent review when configured quality gates require them.
8. Principle integrates implementation, tests, review findings, in-scope repairs, and re-verification.
9. The runtime preserves `NOT_VERIFIED` until acceptance criteria have objective evidence.
10. Exceptions, interrupted tasks, and bounded-tool exhaustion may receive one recovery handoff with checkpoint and tool evidence.
11. The final report distinguishes verified results, failed checks, blocked work, and work not run.

## Interfaces

- The Textual TUI is the primary interactive command center.
- Direct CLI commands support task execution, specialist inspection, and MCP startup.
- The optional MCP server exposes runtime tools to a compatible host.
- The optional VS Code Language Model bridge supplies a provider only; the workflow and specialist runtime remain in the CLI.

## Safety defaults

- Workspace writes are disabled by default in `config/team.toml`; enabling them also requires explicit local consent.
- File paths are confined to the configured workspace and task writes must match assigned requirements and declared paths.
- Sensitive filename/path filtering is useful but is not comprehensive secret detection.
- Command execution requires both `PI2X_COMMANDS_ENABLED=true` and `PI2X_COMMANDS_CONSENT=I_ALLOW_WORKSPACE_COMMANDS`. Commands use an executable allowlist and `shell=False`; this is not an OS sandbox.
- Desktop automation requires its own optional dependencies and two GUI consent flags.
- Deployments, publishing, real-money execution, production changes, and external destructive actions require human authorization.
- Use a disposable branch/worktree and backups for important projects.

## Reliability and continuity

The checked-in defaults and runtime caps bound concurrency, tool rounds, and plan size. A failed or interrupted task receives at most one recovery handoff; recovery does not loop indefinitely. These limits reduce risk but do not guarantee correct reasoning or unattended completion. Use deterministic tests, static analysis, independent review, and human release approval.
