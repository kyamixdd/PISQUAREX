# CLI Reference

Run `pi2x --help` or append `--help` to a command for the parser's current options. `pi2x` with no arguments opens the TUI.

## Workflow

```text
pi2x run TASK [TASK ...] [--workspace PATH] [--parallel N] [--session-id ID]
```

A workflow requires a configured provider. `--workspace` selects the project directory; `--parallel` bounds concurrent tasks; `--session-id` resumes a saved run. Inspect the returned `status`, failures, and evidence. A successful CLI exit is not independent proof that the requested work is correct.

## Agents

```text
pi2x agents list
pi2x agents show AGENT_ID
pi2x agents stats
pi2x agents memory AGENT_ID
pi2x agents classes
pi2x agents gap TASK_TEXT...
pi2x agents history AGENT_ID
pi2x agents assignments
pi2x agents dynamic list [--state STATE]
pi2x agents dynamic show AGENT_ID
pi2x agents dynamic create --name NAME --specialization TEXT --description TEXT --instructions-file PATH [--capabilities CSV]
pi2x agents dynamic archive AGENT_ID [--reason TEXT]
pi2x agents dynamic reactivate QUERY
```

Dynamic-agent creation, archival, and reactivation require `PI2X_LIFECYCLE_CONSENT=I_APPROVE_LIFECYCLE_CHANGES`. Agent inspection does not require a model provider.

## Memory

```text
pi2x memory [stats]
pi2x memory search QUERY [--category CATEGORY] [--status STATUS] [--agent ID] [--shared] [--limit N]
pi2x memory add CONTENT [--category CATEGORY] [--status STATUS] [--importance N] [--tag TAG]
pi2x memory profile
pi2x memory reindex [--limit N]
pi2x memory show MEMORY_ID
pi2x memory migrate
pi2x memory agent AGENT_ID
pi2x memory export AGENT_ID [--format json|markdown] [--out PATH]
pi2x memory backup [--out PATH]
pi2x memory update MEMORY_ID [--content TEXT] [--category CATEGORY] [--status STATUS] [--importance N] [--tag TAG]
pi2x memory clear --confirm
pi2x memory publish MEMORY_ID --agent AGENT_ID [--task TASK_ID]
pi2x memory unpublish MEMORY_ID --agent AGENT_ID
```

`clear --confirm` deletes notes and knowledge relations but preserves checkpoints and work history. Publishing requires verified agent memory and records provenance.

## Evolution

```text
pi2x evolution create TITLE TARGET OBJECTIVE [--baseline-ref REF] [--rollback-ref REF]
pi2x evolution experiment PROPOSAL_ID [--benchmark-json JSON] [--cleanup]
pi2x evolution benchmark [NAME]
pi2x evolution baseline [--run-id RUN_ID]
pi2x evolution status
pi2x evolution proposals [--state STATE]
pi2x evolution show PROPOSAL_ID
pi2x evolution review PROPOSAL_ID
pi2x evolution promote PROPOSAL_ID
pi2x evolution reject PROPOSAL_ID
pi2x evolution rollback VERSION_ID
```

Promotion requires `PI2X_EVOLUTION_CONSENT=I_APPROVE_PROMOTION` and the proposal's validation/review gates.
The built-in `selftest:v1` benchmark is deterministic and provider-free. Baseline pinning accepts only a fully passing self-test run.

## Sessions and verification

```text
pi2x session [list]
pi2x session show SESSION_ID
pi2x session resume SESSION_ID [--parallel N]
pi2x verify --session-id SESSION_ID
```

Verification reports available evidence; it does not infer a release pass from an agent claim.

## Configuration and MCP

```text
pi2x config
pi2x mcp
pi2x mcp servers
pi2x mcp status
pi2x mcp discover
pi2x mcp call SERVER TOOL [JSON_ARGUMENTS]
```

Bare `pi2x mcp` starts PI²: X's MCP server. The subcommands manage configured external MCP clients. External connections and tool calls require separate consent; see [Configuration](CONFIGURATION.md) and [Security](../SECURITY.md).

## Exit behavior

Argument errors use argparse's non-zero exit. Handled CLI configuration/runtime errors print a `PI²: X:` message to stderr and return status 2. Workflow results are printed as JSON; inspect their explicit status fields rather than treating process exit status alone as a task-quality signal.