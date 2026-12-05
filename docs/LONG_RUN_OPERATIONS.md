# Long-Run Operations and Recovery

PI²: X is a bounded CLI workflow runtime. The TUI is an interactive front end; it does not turn the process into a background service or guarantee unattended completion.

## Durable storage

- `.pi2x/memory.db`: SQLite project notes, project profile, work history, agent metrics, and audit-related metadata. A legacy `.pi2x/memory.jsonl` file is imported once and retained as a read-only migration source.
- `.pi2x/sessions/<session-id>.json`: atomic workflow checkpoint containing the objective, plan/progress, pending work, failures, task state, changed-file records, command/test evidence, recovery attempts, execution budget, and status.
- `.pi2x/audit.jsonl`: local permission decisions and workspace/process activity. Review it before sharing project state.
- `.pi2x/` is local project state. Review it before sharing and keep it out of source control unless sanitized project memory is intentionally versioned.

## Recommended session protocol

1. Start with `git status`, current branch, project instructions, and baseline checks.
2. Resume a known session ID when continuing; reconcile its checkpoint with current repository state.
3. Retrieve memory using task-specific terms and inspect the returned notes before relying on them.
4. Save concise notes after validated discovery, architecture decisions, reproduced bugs, and important failures.
5. Checkpoint after each bounded batch, not only at the end.
6. Stop safely when context or execution budget is low; preserve a handoff with the next action and evidence.
7. On restart, inspect current files and diffs before trusting stored state.
8. A running task with saved progress is reassigned to `recovery_specialist`; it must inspect partial edits and continue from the handoff rather than blindly repeat the task.
9. Keep implementation, integration, tests, review, in-scope repairs, and re-verification within the delivery flow.
10. A blocker should hold dependent tasks by default. Continue unrelated ready work unless fail-fast behavior is explicitly configured.
11. Stop before destructive operations, external publishing, billing, deployment, or production changes unless explicitly approved.

## Memory quality rules

- Store concise, atomic notes, one fact or decision per note.
- Include source and confidence when a note is not directly verified.
- Mark stale assumptions and supersede them rather than silently rewriting history.
- Do not store credentials or private data.
- Memory retrieval is lexical ranking, not perfect semantic recall.

## Long-running reliability

Task batches, provider calls, tool rounds, plan size, concurrency, and recovery attempts are bounded. Never retry an identical failure indefinitely. Preserve logs and artifacts for failures. Recovery is limited to one handoff per task; if it fails or is exhausted, preserve the blocker for human review or a new approved plan.

The TUI can display workflow output during an active process, but closing the process ends that interactive run unless a checkpoint was saved. Use the reported session ID to resume. Final release requires independent evidence for every mandatory acceptance criterion and a human release decision.

## Session and memory commands

```powershell
pi2x session
pi2x session list
pi2x session show <session-id>
pi2x session resume <session-id>
pi2x memory
pi2x memory add "Decision: keep API errors in the stable error schema" --category semantic --status verified
pi2x memory search "API error schema"
pi2x memory update <memory-id> --content "Superseding decision" --status verified
pi2x memory profile
pi2x memory clear --confirm
```

`memory clear --confirm` deletes notes and knowledge relations, not session checkpoints or work history. The project profile is refreshed at each workflow start and can be refreshed manually. It inventories visible manifests, layout, dependencies, and common commands; review detected facts against the repository. Active/verified notes are still prompts for investigation, not authority over current files.

## Execution limits

`config/team.toml` `[execution]` controls maximum runtime, recovery attempts, tool invocations, command duration, shutdown behavior, and optional model-cost limits. A finite `max_model_cost_usd` requires provider-reported `usage.cost_usd` or both configured input/output token rates; otherwise execution stops rather than pretending the spend is measurable. A provider call already in flight cannot be recalled, so cost limits are checked after each response as well as before later calls.

The `[security]` table controls permission level, workspace directories, command allowlist, network-capable command policy, browser enablement, MCP tool approvals, and allowed browser/MCP origins. `network_enabled=false` blocks recognized network-oriented command invocations and remote browser/MCP requests; it is not an OS firewall. Arbitrary Python or project code still runs with the process's OS permissions.

Normal workflow completion and cooperative cancellation close the browser and stop child processes by default. A forced runtime or OS termination may leave child processes behind; inspect `.pi2x/processes/` and the OS process list before resuming.
