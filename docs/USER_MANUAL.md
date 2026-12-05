# PI²: X User Manual

PI²: X is operated from the terminal. Its primary interface is a Textual TUI; direct subcommands are available for scripting and focused workflows. The specialist prompts under `agents/` are the canonical team definition.

## Install

Python 3.11 or newer is required.

See the [Installation Guide](INSTALLATION.md) for virtual-environment setup, optional extras, and wheel verification.

```bash
python -m pip install -e ".[dev]"
```

This installs the CLI, Textual TUI, MCP runtime, and development/test dependencies. For optional desktop automation, install `.[desktop]` as described in [Desktop Testing](DESKTOP_TESTING.md).

## Launch the terminal interface

```bash
pi2x
pi2x tui
pi2x-tui
```

Running `pi2x` with no subcommand opens the TUI.

### TUI controls

- Arrow keys: move between menu controls.
- Enter: activate the focused menu item.
- `Ctrl+N`: focus a new task.
- `Ctrl+A`: open the specialist directory.
- Escape: focus the task input or close a modal.
- `Q` or `Ctrl+C`: exit the TUI.
- Enter in the task input: submit a task to Principle.

The current TUI sidebar provides New task, Agents, Provider setup, Settings, and Analytics actions. Provider setup lets you save an OpenAI-compatible endpoint or select a model exposed by the VS Code bridge. Agents opens the specialist directory; Settings and Analytics print local configuration and runtime diagnostics. These views are informational, not full settings editors or live telemetry dashboards. Search/filter/category selectors are not exposed in the current visible UI; use the direct agent commands for lookup.

In Provider setup, enter the endpoint, model ID, optional API key, and timeout, then select **Save provider**. Saving validates the settings but does not send a request; the next workflow uses the selected provider. On Windows, the API key is encrypted with the current user's DPAPI credentials. On other platforms it is stored in the user's configuration file with restrictive file permissions. Leave the key field blank to keep an existing key for the same endpoint and model.

See [TUI Guide](TUI_GUIDE.md) for the interface description and known limits.

## Direct CLI commands

See the [CLI Reference](CLI_REFERENCE.md) for the full command and subcommand list.

### Run a workflow

```bash
pi2x run "Inspect this project, fix the failing tests, and verify the result"
```

Options:

- `--workspace <path>`: select the project directory.
- `--parallel <number>`: set the maximum concurrent specialist tasks.
- `--session-id <id>`: resume a saved workflow checkpoint.

A run requires a configured provider adapter. Provider selection is explicit. To use a model already exposed to VS Code, configure the optional bridge described in [Provider Configuration](PROVIDERS.md); other IDE credentials are not automatically inherited.

### Inspect specialists

```bash
pi2x agents list
pi2x agents show backend_engineer
pi2x config
pi2x session list
pi2x session show <session-id>
pi2x verify --session-id <session-id>
```

Agent listing, configuration display, and saved-session inspection do not require a model provider. Model-backed workflows, resuming model work, and provider commands require a configured provider.

### Start the optional MCP server

```bash
pi2x mcp
```

This exposes PI²: X runtime tools to an MCP-compatible host. It is an adapter to the same Python runtime; the separate VS Code extension provides model access but does not host the workflow runtime. See [Provider Configuration](PROVIDERS.md).

## Provider setup

See [Provider Configuration](PROVIDERS.md) for the provider interface, routing, limits, and troubleshooting.

The built-in provider supports OpenAI Chat Completions-compatible endpoints with tool calling. Configure the provider factory, endpoint, model, and optional API key in the environment used to launch PI²: X.

PowerShell:

```powershell
$env:PI2X_PROVIDER_FACTORY = "pi2x.providers.openai_compatible:create_provider"
$env:PI2X_CHAT_BASE_URL = "https://your-provider.example/v1"
$env:PI2X_CHAT_MODEL = "your-tool-capable-model"
$env:PI2X_CHAT_API_KEY = "your-secret-key"
pi2x
```

Use the local endpoint and model identifier for a local compatible server. Keep credentials out of source control. PI²: X does not automatically load `.env` files.

## Workspace and configuration

See the [Configuration Reference](CONFIGURATION.md) for all settings consumed by the runtime.

- Team defaults: `config/team.toml`.
- Workspace: current directory by default; use `--workspace` or `PI2X_WORKSPACE` to select another path.
- PI²: X home: `PI2X_HOME` can point to a directory containing `agents/BOSS.md` and `config/team.toml`.

Workspace writes, command execution, and desktop automation have separate safety controls. All are disabled unless their respective configuration and consent requirements are met. Review [SECURITY.md](../SECURITY.md) and [Write Safety](WRITE_SAFETY.md) before enabling them.

## Sessions and recovery

Workflow checkpoints and explicit project notes are stored under the workspace's `.pi2x/` state directory. Reuse the session ID reported by a workflow with `--session-id`. On resume, inspect the current repository and working tree rather than trusting stored state blindly.

```powershell
pi2x session
pi2x session list
pi2x session show <session-id>
pi2x session resume <session-id>
```

### Project memory

`pi2x memory` shows memory statistics. `pi2x memory profile` refreshes a read-only inventory of manifests, layout, dependencies, and common build/test commands; the same profile refreshes automatically at workflow start.

Memory search uses FTS5 by default. To enable hybrid semantic retrieval, run a trusted Ollama server with an embedding model, set `PI2X_EMBEDDING_MODEL` (and optionally `PI2X_EMBEDDING_BASE_URL`), then run `pi2x memory reindex` to index existing notes. New notes are indexed as they are written. No model is downloaded by PI²: X.

For knowledge shared across project workspaces, set `PI2X_GLOBAL_MEMORY_PATH` to a user-owned SQLite file. Only verified notes explicitly published with `pi2x memory publish` are copied there; `pi2x memory unpublish` removes that project's copy from shared retrieval. Private notes and unverified claims remain project-local.

```powershell
pi2x memory add "Decision: retain the public API error shape" --category semantic --status verified
pi2x memory search "public API error"
pi2x memory update <memory-id> --content "Superseding decision" --status verified
pi2x memory clear --confirm
pi2x memory reindex --limit 5000
pi2x memory publish <memory-id> --agent backend_engineer --task T-1
pi2x memory unpublish <memory-id> --agent backend_engineer
```

Memory clearing requires confirmation and removes notes/knowledge only; checkpoints and work history remain. Search is lexical. Current source and test results outrank remembered facts.

### Bounded execution

`config/team.toml` `[execution]` sets runtime, tool-call, repair, command-duration, model-cost, concurrency, and shutdown limits. Cost enforcement requires provider-reported cost or configured input/output token rates. `[security]` configures permission level, allowed workspace directories/commands, network policy, and browser origins. Network policy is not an OS firewall or sandbox.

### External MCP clients

External MCP clients are disabled by default; bare `pi2x mcp` continues to start PI²: X's own MCP server. Install the optional JSON Schema validator before enabling external clients:

```powershell
python -m pip install -e ".[mcp-client]"
```

Configure servers under `[mcp]` and `[[mcp.servers]]` in `config/team.toml`. Set `allowed_tools` explicitly; discovered tools not on that list are shown in discovery/status but are never offered to the model. Stdio environment values can use `${ENV:VARIABLE_NAME}` references. Remote streamable HTTP servers require HTTPS, `network_enabled = true`, and their exact origin in `[security].allowed_mcp_origins`.

```powershell
$env:PI2X_MCP_CONSENT = "I_ALLOW_MCP_SERVERS"
$env:PI2X_MCP_TOOL_CONSENT = "I_ALLOW_MCP_TOOL_EXECUTION"
pi2x mcp servers
pi2x mcp status
pi2x mcp discover
pi2x mcp call local-docs search_docs '{"query":"setup"}'
```

Connections are established for one workflow/CLI operation and closed afterward. External tools run with the MCP server's OS permissions; connect only to servers you trust and use an OS sandbox for stronger isolation.

## Specialist source of truth

Principle's runtime prompt (`agents/BOSS.md`), 62 specialist role prompts, Engineering Constitution, and operational skills live under `agents/`. The Python registry reads role markdown from this directory. Keep these files intact when restructuring the project: they define the engineering team's expertise and execution rules.
