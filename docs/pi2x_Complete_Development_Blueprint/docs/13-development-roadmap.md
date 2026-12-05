# 13. Development Roadmap

Implement incrementally. Do not build every subsystem simultaneously.

## Phase 0 — Repository discovery and specification
Inspect repository/branch/working tree/open PRs/CI; read project instructions and prompts; inventory current CLI, TUI, core, providers, workspace, memory and MCP; identify working features and gaps; map blueprint to actual paths; define module ownership, dependencies, schemas, interfaces and acceptance tests; preserve working code.
**Exit:** approved implementation map and baseline tests.

## Phase 1 — Foundation
Core lifecycle, CLI, config/schema validation, service registration, logging, database/migrations, workspace detection and health.
**Exit:** clean startup and basic CLI tests.

## Phase 2 — Model runtime
Provider abstraction, local provider, registry/health, normalized chat/tool calls, routing/fallback, context and cost tracking.
**Exit:** provider contract tests and local profile.

## Phase 3 — Orchestration
Principle, task graph, planner/decomposer, delegation, scheduler, execution controller, retry/budget and completion validation.
**Exit:** bounded multi-step execution.

## Phase 4 — Workforce
Register 50 identities; role prompts/capabilities/permissions; Agent Creator; dynamic registry/lifecycle; archive/reactivate; evaluation.
**Exit:** identity and lifecycle tests.

## Phase 5 — Memory
SQLite schema/migrations; personal namespaces; six categories; work records; full-text and optional vector retrieval; shared knowledge/provenance; backup/recovery.
**Exit:** persistence across restart/archive/reactivation.

## Phase 6 — Engineering execution
Filesystem, terminal, Git, repository/code analysis, isolation/locks, test runner, debug/repair, change tracking and review.
**Exit:** end-to-end code task with evidence.

## Phase 7 — Testing lab
Unit/integration/system, API/database, browser, optional desktop, regression/performance and evidence reports.
**Exit:** repeatable validation.

## Phase 8 — TUI
Dashboard, task monitor, workforce, agent details, memory, models, connections/MCP, evolution, permissions, logs and sessions.
**Exit:** screens connected to real runtime state.

## Phase 9 — Integrations
MCP, GitHub, browser, database and optional desktop automation with scoped permissions.
**Exit:** independently testable connections.

## Phase 10 — Evolution
Baselines, experience/failure analysis, isolated experiments, prompt/skill/workflow proposals, regression, versioning, rollback and independent approval.
**Exit:** demonstrable validated improvement and rollback.

## Phase 11 — Reliability/security
Permission hardening, secrets, audit, resources, checkpoints, recovery, corruption/restart and stress testing.
**Exit:** recovery/security tests pass.

## Phase 12 — Release
Packaging, clean install/upgrade, supported platform verification, docs, known limitations and release audit.
**Exit:** release criteria pass or explicitly state unsupported/not verified.

## Dependency rules
Do not build evolution before reliable work history and benchmarks. Do not scale workforce before runtime/scheduler. Do not add many integrations before tool permissions are stable. Do not call mocked TUI screens complete.
