# Project structure

The runtime is organized by responsibility under `src/pi2x/`. Specialist role prompts and operational skills remain in the repository-level `agents/` directory; team defaults remain in `config/`.

```text
PI²: X/
├── src/pi2x/
│   ├── cli/
│   │   ├── main.py
│   │   ├── commands/
│   │   │   ├── run.py
│   │   │   ├── agents.py
│   │   │   ├── config.py
│   │   │   ├── memory.py
│   │   │   ├── mcp_client.py
│   │   │   ├── session.py
│   │   │   └── verify.py
│   │   └── output.py
│   ├── core/
│   │   ├── engine.py
│   │   ├── orchestrator.py
│   │   ├── tasks.py
│   │   └── verification.py
│   ├── evolution/
│   ├── lifecycle/
│   ├── memory/
│   ├── providers/
│   ├── workspace/
│   ├── browser.py
│   ├── engine.py                 # legacy import shim
│   ├── gui.py
│   ├── mcp_client.py
│   ├── provider.py               # legacy import shim
│   ├── registry.py
│   ├── logging_config.py         # structured, redacted stderr diagnostics
│   ├── security.py
│   ├── server.py
│   ├── tui.py
│   └── mcp/
├── agents/
├── config/
├── tests/
├── evals/
├── scripts/                      # reproducible package build/validation
├── vscode-extension/             # optional VS Code Language Model bridge
├── website/                      # PI²: X project biography
├── docs/
├── pyproject.toml
└── README.md
```

## Package responsibilities

- `cli/`: argument parsing, default TUI launch, command handlers, and terminal output.
- `core/`: Principle-led execution engine, orchestration facade, typed task state, and evidence-based verification.
- `evolution/`: work experience, benchmark evaluation, agent metrics, and controlled improvement records.
- `lifecycle/`: permanent roster, dynamic-agent lifecycle, registration, and assignment.
- `providers/`: provider-neutral protocol and model/API adapters.
- `browser.py`: optional, headless Playwright session with origin restrictions, page assertions, screenshots, and diagnostics.
- `security.py`: permission levels and local JSONL audit records for tool decisions.
- `logging_config.py`: JSON-lines application diagnostics with common-secret redaction.
- `workspace/`: scoped project filesystem access, guarded writes, command allowlists, and rollback.
- `memory/`: explicit project memory and session checkpoints.
- `mcp_client.py`: optional, permission-gated external MCP client.
- `mcp/`: optional MCP entry point over the same runtime.
- `tui.py`: the reference-inspired Textual terminal command center.
- `gui.py`: optional desktop automation adapter; remains disabled unless local consent is configured.
- `registry.py`: loads the canonical specialist prompts from `agents/`.
- `server.py`: shared runtime construction and MCP tool definitions.
- `vscode-extension/`: optional loopback bridge to models exposed by the VS Code Language Model API; it is not an agent host.

## Entry points

- `pi2x` and `pi2x tui`: launch the TUI.
- `pi2x run ...`: execute a workflow.
- `pi2x agents list|show ...`: inspect specialists without requiring provider credentials.
- `pi2x config`: display non-secret effective configuration.
- `pi2x session list|show ...`: inspect saved checkpoints.
- `pi2x verify --session-id ...`: report evidence state; it does not infer a release pass from agent claims.
- `pi2x mcp`: start the optional MCP server.

Top-level import shims remain for internal compatibility. New code should import the engine from `pi2x.core`, provider contracts from `pi2x.providers.base`, and workspace/memory APIs from their respective packages.
