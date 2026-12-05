# 8. Complete Repository and Source Architecture

## Proposed repository tree

```text
PI²: X/
├── pyproject.toml, README.md, LICENSE, CHANGELOG.md, CONTRIBUTING.md, SECURITY.md
├── .gitignore, .env.example, Makefile
├── .github/workflows/{tests,lint,typecheck,security,release}.yml
├── .agents/{skills,instructions,audit}/
├── config/
│   ├── app.yaml, runtime.yaml, models.yaml, agents.yaml
│   ├── orchestration.yaml, memory.yaml, evolution.yaml
│   ├── tools.yaml, mcp.yaml, security.yaml, permissions.yaml
│   ├── testing.yaml, logging.yaml, tui.yaml, workspace.yaml
│   └── environments/{development,testing,production}.yaml
├── prompts/{system,orchestration,agents,planning,execution,debugging,verification,memory,evolution}/
├── agents/{base,additional,dynamic,archived,templates,skills,registry}/
├── src/pi2x/
│   ├── __init__.py, __main__.py
│   ├── cli/ tui/ core/ orchestration/ agents/
│   ├── models/ providers/ memory/ evolution/
│   ├── tools/ integrations/ mcp/ workspace/ execution/
│   ├── testing/ security/ permissions/ sessions/ projects/
│   ├── monitoring/ logging/ events/ storage/ recovery/
│   ├── packaging/ utils/
├── data/                         # runtime only; normally gitignored
├── tests/{unit,integration,system,agents,memory,evolution,providers,tools,tui,security,performance,regression,fixtures}/
├── scripts/{setup,bootstrap,migrate,backup,restore,benchmark,diagnostics}.py
├── docs/{architecture,installation,configuration,agents,memory,evolution,integrations,security,development,troubleshooting}/
└── build/{packaging,release}/
```

## Core source modules

### `core/`
`application.py`, `bootstrap.py`, `lifecycle.py`, `service_container.py`, `dependency_manager.py`, `component_registry.py`, `health.py`, `state.py`, `exceptions.py`. Initializes subsystems, manages lifecycle, registers services, checks health and coordinates shutdown/recovery.

### `cli/`
`main.py`, commands for run/init/tui/agents/models/memory/projects/sessions/config/tools/mcp/evolution/verify/backup/diagnostics, argument parsing, command registry and output.

### `orchestration/`
Principle, coordinator, task manager/graph, planner/decomposer, delegation, agent scheduler, dependency resolver, execution controller, progress tracker, result aggregator, conflict resolver, consensus, retry/budget managers and completion validator.

### `agents/` runtime
Agent interface/runtime/loader/registry/factory/creator/executor/scheduler/identity/permissions/capabilities/skills/memory/history/evaluator/versioning/archiver/reactivator/lifecycle/dynamic manager/workforce manager.

### `memory/`
Engine, manager, registry, writer/reader/retriever/ranker/consolidator/deduplicator/validator/expiration/versioning/permissions, embeddings, vector/full-text indexes, knowledge graph, shared/project and six category memories, agent namespace/history/work records, SQLite/vector/file storage, backup and recovery.

### `models/` and `providers/`
Model manager/registry/catalog/selector/router/capabilities/benchmarks/fallback/health/token/cost/context and normalized adapters; provider base/registry/local/cloud/custom implementations.

### `execution/` and `workspace/`
Command runner, process manager, sandbox manager, workspace locks, timeouts, resource monitor, job queue/scheduler, output capture and result manager; repository scanner, file indexer, project/language detection, dependency/architecture analysis, change tracking, file manager and isolation.

### `tools/`, `integrations/`, `mcp/`
Tool registry/dispatcher/validation; external connection adapters; MCP client/server registry/discovery/authentication/permissions/health.

### `security/` and `permissions/`
Security manager, policy engine, secret/credential stores, input/output validation, audit logger, command safety, workspace guard, network policy, threat detection; permission manager, roles, capability policies, approvals and audit.

### `testing/`, `monitoring/`, `logging/`, `recovery/`
Test discovery/runner/reporter; system/agent/task/model/resource/connection monitors; structured execution/agent/audit logs; checkpoint, session/database recovery, backup/restore and integrity checks.

## Source definitions vs runtime implementation
Root `agents/` contains declarative role definitions, instructions, templates, skills and registry metadata. `src/pi2x/agents/` loads, runs and manages them. Runtime data is not source code and should normally be stored in platform-specific user data directories, excluded from Git.
