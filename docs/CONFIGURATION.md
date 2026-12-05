# Configuration Reference

## Files and precedence

The installed package resolves its home directory from `PI2X_HOME` or packaged resources. `config/team.toml` under that home supplies team, workflow, quality, execution, security, and MCP settings. Settings saved from TUI Settings are stored separately in `%APPDATA%\PI2X\tui-settings.json` on Windows or `$XDG_CONFIG_HOME/pi2x/tui-settings.json` (default `~/.config/pi2x/tui-settings.json`) elsewhere; these user-level values override matching TOML keys without rewriting the project file. `PI2X_WORKSPACE` and other explicitly supported environment variables take precedence. Provider credentials and model selection remain in the separate provider-settings file. There is no automatic `.env` loading.

Run `pi2x config` to inspect a non-secret subset of effective settings. It intentionally does not print API keys.

Open **Settings** in the TUI to edit workspace, workflow and quality gates, execution limits, permission level, allowlists, network/browser policy, and MCP configuration. Provider setup is available from the same screen. MCP server definitions use JSON; reference credentials with `${ENV:VARIABLE}` rather than entering secret values. Workspace write, command, desktop, browser, MCP, lifecycle, and evolution consent choices require a separate confirmation and are saved as user-level defaults. They are applied to future CLI runs unless explicit process environment variables override them. Permission levels, allowlists, browser origins, capability settings, and optional dependencies still constrain what can run; enabling MCP does not create server definitions.

## `config/team.toml`

| Section | Effective keys | Purpose |
|---|---|---|
| `[team]` | `workspace`, `write_enabled`, `max_parallel_agents`, `max_tool_rounds_per_agent`, `max_plan_tasks` | Workspace default, write opt-in, orchestration bounds |
| `[workflow]` | `require_review`, `require_tests_for_code_changes`, `stop_on_blocker` | Workflow gates and fail-fast behavior |
| `[quality_gates]` | `require_independent_review`, `require_tests_for_code_changes`, `max_plan_tasks` | Required review/tests and plan-size cap |
| `[execution]` | `max_runtime_seconds`, `max_repair_attempts`, `max_tool_invocations`, `max_command_duration_seconds`, `shutdown_behavior`, optional model-cost fields | Runtime, recovery, command, shutdown, and spend bounds |
| `[security]` | `permission_level`, `allowed_directories`, `allowed_commands`, `network_enabled`, `browser_enabled`, `allowed_browser_origins`, `allowed_mcp_origins`, `approval_required` | Permission level, workspace/process boundaries, network origins, consent requirements |
| `[mcp]` | `enabled`, consent variable/value names, `servers` | External MCP client enablement and server definitions |

Cost limits are meaningful only when the provider reports `usage.cost_usd` or both input/output token rates are configured. The runtime fails closed when a cap is set but cost cannot be measured. `shutdown_behavior = "stop"` terminates child processes started by the workflow; `"keep"` opts out.

There is no `[desktop]` configuration section. Desktop enablement and consent are process environment controls. Only keys listed above are read by the current runtime; unknown TOML keys do not activate behavior.

## Environment variables

| Variable | Meaning |
|---|---|
| `PI2X_HOME` | Package/agent/config root containing `agents/BOSS.md` |
| `PI2X_WORKSPACE` | Project workspace root |
| `PI2X_PROVIDER_FACTORY` | Provider factory `module:callable` |
| `PI2X_PROVIDER_SETTINGS` | Optional path override for the saved provider profile; defaults to `%APPDATA%\PI2X\provider-settings.json` on Windows or `$XDG_CONFIG_HOME/pi2x/provider-settings.json` (default `~/.config/pi2x/provider-settings.json`) elsewhere |
| `PI2X_TUI_SETTINGS` | Optional path override for persisted non-secret TUI settings; defaults to `%APPDATA%\PI2X\tui-settings.json` on Windows or `$XDG_CONFIG_HOME/pi2x/tui-settings.json` (default `~/.config/pi2x/tui-settings.json`) elsewhere |
| `PI2X_LOG_LEVEL` | Standard logging level for JSON-lines stderr logs; defaults to `WARNING` |
| `PI2X_CHAT_BASE_URL`, `PI2X_CHAT_MODEL`, `PI2X_CHAT_API_KEY`, `PI2X_CHAT_TIMEOUT_SECONDS` | Built-in compatible provider settings |
| `PI2X_CHAT_LIGHT_BASE_URL`, `PI2X_CHAT_LIGHT_MODEL`, `PI2X_CHAT_LIGHT_API_KEY`, `PI2X_MODEL_ROUTE` | Optional purpose-based model routing |
| `PI2X_EMBEDDING_BASE_URL`, `PI2X_EMBEDDING_MODEL` | Optional loopback-only Ollama embeddings for hybrid semantic + FTS memory retrieval |
| `PI2X_GLOBAL_MEMORY_PATH` | Optional user-level SQLite store for explicitly published, verified memories shared across projects |
| `PI2X_PERMISSION_LEVEL` | Per-process permission-level override |
| `PI2X_WRITES_ENABLED`, `PI2X_WRITES_CONSENT` | Workspace writes; consent value is `I_ALLOW_WORKSPACE_WRITES` |
| `PI2X_COMMANDS_ENABLED`, `PI2X_COMMANDS_CONSENT` | Allowlisted commands; consent value is `I_ALLOW_WORKSPACE_COMMANDS` |
| `PI2X_GUI_ENABLED`, `PI2X_GUI_CONSENT` | Desktop automation; consent value is `I_ALLOW_LOCAL_GUI_AUTOMATION` |
| `PI2X_BROWSER_CONSENT` | Browser automation; consent value is `I_ALLOW_BROWSER_AUTOMATION` |
| `PI2X_MCP_CONSENT`, `PI2X_MCP_TOOL_CONSENT` | External MCP connection and tool execution; values are `I_ALLOW_MCP_SERVERS` and `I_ALLOW_MCP_TOOL_EXECUTION` by default |
| `PI2X_LIFECYCLE_CONSENT` | Dynamic agent mutations; value is `I_APPROVE_LIFECYCLE_CHANGES` |
| `PI2X_EVOLUTION_CONSENT` | Evolution promotion; value is `I_APPROVE_PROMOTION` |

Consent variables do not replace OS isolation. Review [Write Safety](WRITE_SAFETY.md), [Desktop Testing](DESKTOP_TESTING.md), and [Security](../SECURITY.md) before enabling sensitive actions.

Semantic retrieval is disabled unless `PI2X_EMBEDDING_MODEL` is set and a compatible Ollama server is reachable at `PI2X_EMBEDDING_BASE_URL` (default `http://127.0.0.1:11434`). PI²: X never downloads embedding models. Without it, memory uses bounded FTS5 lexical retrieval. `pi2x memory reindex` backfills existing project memories; new and updated memories are indexed automatically.

Provider setup in the TUI saves an OpenAI-compatible endpoint or a VS Code bridge model selection in the user provider-settings file. On Windows, API keys are encrypted with DPAPI for the current Windows user. On Unix-like systems, the key is stored in a separate owner-only credentials sidecar while the profile contains only a reference. These user-local files are not an OS keychain and do not protect secrets from other processes running as that user. They are separate from project-local `.pi2x/` data. Saving settings validates locally and does not send an API request.

Cross-project memory is opt-in through `PI2X_GLOBAL_MEMORY_PATH`. Only notes explicitly published by their owning agent, and only with `verified` status, are copied there. Unpublished/private notes remain in the project database. `pi2x memory unpublish` revokes that project's copy from shared retrieval.