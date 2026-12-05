# PI²: X — CLI AI Engineering Team

PI²: X is a local-first, CLI-based AI software engineering team. Principle, its engineering director, coordinates **62 specialist roles** to inspect, plan, implement, test, review, and verify work in a selected project workspace.
Version 1.0.0 is the **MODULUS** release.

The primary interface is a terminal command center (TUI) built with Textual. Direct CLI commands and an optional MCP server are also available. The optional VS Code extension bridges models exposed by the VS Code Language Model API; workflow planning and specialist execution still run in the PI²: X CLI runtime.

## Current capabilities

- Principle-led orchestration and 62 canonical specialist prompts.
- Interactive monochrome terminal interface with task entry, specialist directory, search/filter, category views, and diagnostics.
- Direct task execution and resumable workflow sessions.
- Provider-neutral configuration, including an OpenAI Chat Completions-compatible adapter.
- Workspace inspection and consent-gated file writes with backups and rollback support.
- Configurable execution budgets, resumable checkpoints, project-profile memory, and permission-decision audit records.
- Persistent FTS memory with optional local semantic embeddings and explicitly published cross-project knowledge.
- Separately consent-gated command/process execution, optional headless Playwright browser testing, and desktop GUI automation.
- Optional MCP server exposing the same runtime.
- Optional permission-gated MCP client for discovering and invoking allowlisted external tools.
- Optional VS Code Language Model bridge for using models available to VS Code extensions without copying provider API keys into Python.
- Bounded task concurrency, tool rounds, and recovery handoffs.

The specialist prompts and operational skills under `agents/` are the source of truth. They are not IDE-generated copies.

## Requirements and installation

- Python 3.11+
- A configured model provider for model-backed workflows
- Textual is installed as a runtime dependency for the TUI

On Windows, run `dist/PI2X-Setup-1.0.0.exe` for the interactive per-user setup. On macOS, run `bash ./Install-pi2x.sh` from the source checkout for a per-user CLI install. Both preserve the included VS Code provider bridge integration; see [the installation guide](docs/INSTALLATION.md) for platform-specific setup and optional components.

From a source checkout:

```bash
python -m pip install -e ".[dev]"
```

Optional desktop automation dependencies:

```bash
python -m pip install -e ".[desktop]"
```

Optional Playwright browser testing:

```bash
python -m pip install -e ".[browser]"
python -m playwright install chromium
```

Optional MCP JSON Schema validation for external client servers:

```bash
python -m pip install -e ".[mcp-client]"
```

## Launch PI²: X

Start the TUI:

```bash
pi2x
# equivalent
pi2x tui
# standalone entry point
pi2x-tui
```

Run a task directly:

```bash
pi2x run "Inspect this project, fix the failing tests, and verify the result"
```

Select a workspace and concurrency:

```bash
pi2x run "Implement the feature and test it" --workspace ./my-project --parallel 4
```

Resume a workflow:

```bash
pi2x run "Continue the previous task" --session-id <session-id>
```

List or inspect specialists:

```bash
pi2x agents list
pi2x agents show backend_engineer
```

Start the optional MCP server:

```bash
pi2x mcp
```

See [the TUI guide](docs/TUI_GUIDE.md) and [the user manual](docs/USER_MANUAL.md) for complete usage details.

## Provider configuration

The built-in adapter supports OpenAI Chat Completions-compatible endpoints with tool calling. Configure it in the environment used to launch PI²: X:

```powershell
$env:PI2X_PROVIDER_FACTORY = "pi2x.providers.openai_compatible:create_provider"
$env:PI2X_CHAT_BASE_URL = "https://your-provider.example/v1"
$env:PI2X_CHAT_MODEL = "your-tool-capable-model"
$env:PI2X_CHAT_API_KEY = "your-secret-key"
pi2x
```

On macOS or Linux, use the equivalent Bash environment variables:

```bash
export PI2X_PROVIDER_FACTORY="pi2x.providers.openai_compatible:create_provider"
export PI2X_CHAT_BASE_URL="https://your-provider.example/v1"
export PI2X_CHAT_MODEL="your-tool-capable-model"
export PI2X_CHAT_API_KEY="your-secret-key"
pi2x
```

For a local compatible server, use its local endpoint and model identifier. Do not commit credentials. PI²: X does not automatically load a project `.env` file.

## VS Code model bridge

Install the included extension from the workspace with `code --install-extension "pi2x IDE Model Bridge-1.0.0.vsix"`, or use the extension development workflow in [the bridge guide](vscode-extension/README.md). In VS Code, run **PI²: X: Connect IDE Model** to choose a model, then use `pi2x provider status` and `pi2x provider use <model-id>`. This integration supplies a model provider only; it does not replace the CLI workflow runtime or create IDE-native specialist agents.

## Permissions and safety

Workspace writes are disabled by default. Enabling them requires both the project configuration and explicit process-level consent. Command execution and desktop automation use separate opt-in controls. These controls are not an operating-system sandbox.

Review [SECURITY.md](SECURITY.md), [write safety](docs/WRITE_SAFETY.md), and [desktop testing](docs/DESKTOP_TESTING.md) before enabling permissions. Use a disposable worktree, test account, or VM for higher-risk work.

## VS Code setup and project biography

This checkout includes VS Code pytest discovery settings in `.vscode/settings.json`.

Open the project in VS Code, install dependencies, and activate `.venv`:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev,browser]"
python -m playwright install chromium
```

Preview the biography page with `python -m http.server 4173 --directory website`, then open `http://127.0.0.1:4173`. Run `python -m pytest -q tests/test_browser.py tests/e2e` for browser verification and `python evals/run_planning_benchmark.py --self-test` for the provider-free Evolution Core self-test.

To use PI²: X as an MCP server, configure your MCP host to launch `pi2x mcp` from the installed environment and approve only the tools the task requires. Without a provider, MCP discovery and provider-free benchmark/agent commands remain usable, but model-backed workflow execution requires `PI2X_PROVIDER_FACTORY`, a chat base URL, model, and API key.

## Project layout

```text
PI²: X/
├── agents/                 # Principle, 62 specialist prompts, skills, constitution
├── config/                 # Team and workflow configuration
├── docs/                   # User, architecture, safety, and verification docs
├── evals/                  # Agent quality and planning evaluations
├── scripts/                # Reproducible package build and validation
├── src/pi2x/
│   ├── cli/                # CLI entry point and command handlers
│   ├── core/               # Workflow engine, orchestration, and verification
│   ├── evolution/          # Experience, evaluation, and improvement records
│   ├── lifecycle/          # Permanent and dynamic agent lifecycle
│   ├── memory/             # SQLite memory, retrieval, and agent namespaces
│   ├── mcp/                # Optional MCP server entry point
│   ├── providers/          # Provider adapters and routing
│   ├── workspace/          # Scoped project and process operations
│   ├── browser.py          # Optional browser automation
│   ├── mcp_client.py       # Optional external MCP client
│   ├── registry.py         # Specialist discovery
│   ├── logging_config.py   # Structured, redacted runtime diagnostics
│   ├── security.py         # Permission and audit controls
│   ├── server.py           # Shared runtime and MCP tool definitions
│   └── tui.py              # Textual terminal command center
└── tests/                  # Runtime regression and TUI tests
```

## Documentation

- [Documentation index](docs/INDEX.md)
- [Installation guide](docs/INSTALLATION.md)
- [TUI guide](docs/TUI_GUIDE.md)
- [CLI user manual](docs/USER_MANUAL.md)
- [CLI reference](docs/CLI_REFERENCE.md)
- [Configuration reference](docs/CONFIGURATION.md)
- [Provider configuration](docs/PROVIDERS.md)
- [Agent directory](docs/AGENT_DIRECTORY.md)
- [Team architecture](docs/TEAM_ARCHITECTURE.md)
- [Workflow](docs/WORKFLOW.md)
- [Long-run operations](docs/LONG_RUN_OPERATIONS.md)
- [Write safety](docs/WRITE_SAFETY.md)
- [Desktop testing](docs/DESKTOP_TESTING.md)
- [Verification protocol](docs/VERIFICATION_PROTOCOL.md)
- [Development guide](docs/DEVELOPMENT.md)
- [Automated testing](docs/TESTING.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Quality scorecard](docs/QUALITY_SCORECARD.md)
- [Security policy](SECURITY.md)

PI²: X reports evidence and limitations; an agent's completion message alone is not proof that a task is correct or release-ready. A human remains responsible for approving consequential external actions and releases.


## Project structure

The runtime is split into `src/pi2x/cli`, `core`, `providers`, `workspace`, `memory`, and `mcp`. See [Project Structure](docs/PROJECT_STRUCTURE.md) for the full source map and responsibilities.
# PISQUAREX
# PISQUAREX
