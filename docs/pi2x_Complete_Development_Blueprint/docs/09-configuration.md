# 9. Configuration Architecture

## Proposed files
`app.yaml`, `runtime.yaml`, `models.yaml`, `agents.yaml`, `orchestration.yaml`, `memory.yaml`, `evolution.yaml`, `tools.yaml`, `mcp.yaml`, `security.yaml`, `permissions.yaml`, `testing.yaml`, `logging.yaml`, `tui.yaml`, `workspace.yaml`, plus `environments/{development,testing,production}.yaml`.

## Ownership
- app: identity and defaults
- runtime: execution, concurrency and resource limits
- models: providers and routing
- agents: workforce definitions/defaults
- orchestration: Principle, planning, delegation and retries
- memory: storage, namespaces and retrieval
- evolution: experiments, benchmarks and promotion
- tools: tool definitions
- mcp: MCP servers
- security: security policies
- permissions: roles and approvals
- testing: discovery, commands and thresholds
- logging: levels and retention
- tui: terminal preferences
- workspace: project boundaries and isolation

## Illustrative agent configuration
```yaml
workforce:
  base_agents: 25
  additional_agents: 25
  dynamic_agents: unlimited
execution:
  max_concurrent_agents: 4
  max_task_retries: 3
  require_task_verification: true
agent_creator:
  enabled: true
  check_existing_agents_first: true
  check_archived_agents: true
  preserve_identity_on_reactivation: true
  require_evaluation: true
memory:
  individual_namespace: true
  persistent_history: true
  shared_knowledge: true
  preserve_archived_memory: true
```
`unlimited` means no arbitrary identity count cap, not unlimited compute or active concurrency.

## Illustrative memory configuration
```yaml
memory:
  backend: sqlite
  persistent: true
  namespaces:
    per_agent: true
    per_project: true
    per_session: true
  categories:
    identity: true
    episodic: true
    semantic: true
    procedural: true
    failure: true
    evolution: true
  retrieval:
    full_text: true
    vector_search: true
    relevance_ranking: true
    validate_stale_records: true
  knowledge_sharing:
    enabled: true
    require_provenance: true
    require_verification: true
  backup:
    enabled: true
    automatic: true
```

## Precedence
Built-in safe defaults → application config → environment config → user config → environment variables → supported command overrides. Document precedence. Keep secrets out of YAML and Git.

## Validation
Use typed configuration models and schemas. Validate required fields, unknown keys, types, ranges, provider requirements, permissions and incompatible settings at startup. Fail clearly rather than silently ignoring invalid settings.
