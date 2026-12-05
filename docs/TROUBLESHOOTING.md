# Troubleshooting

## Check the active installation

Multiple Python installations or editable installs can make the CLI run a different checkout than the one open in the editor. Activate the intended virtual environment, then inspect the version and imported module:

```powershell
python -m pip show pi2x-coding-team
python -c "import pi2x; print(pi2x.__file__)"
python -m pi2x.cli --help
```

If the module path points to another checkout, install this repository into the active environment with `python -m pip install -e ".[dev]"`. Prefer a dedicated virtual environment; do not uninstall unrelated global packages as a first step.

If the `pi2x` command is not recognized or reports another checkout, activate this repository's `.venv`, run `python -m pip install -e ".[dev]"`, then open a fresh terminal. On Windows, the user-level installer is `Install-pi2x.cmd`; verify with `Get-Command pi2x` and `pi2x --version`.

## Provider errors

- **No Python chat provider is configured:** set `PI2X_PROVIDER_FACTORY`, `PI2X_CHAT_BASE_URL`, and `PI2X_CHAT_MODEL`; see [Provider Configuration](PROVIDERS.md).
- **Cannot reach endpoint:** verify DNS/network access, endpoint path, HTTPS for remote endpoints, model identifier, and `PI2X_CHAT_TIMEOUT_SECONDS`.
- **Malformed response/tool calls:** confirm the provider implements the OpenAI Chat Completions-compatible response shape and tool calling. The bundled adapter does not stream.
- **Cost limit cannot be measured:** provide `usage.cost_usd` or both configured token rates before enabling a model-cost cap.

## Agent/config resources

If startup says it cannot locate the agent directory, verify the installed package and its resources. Set `PI2X_HOME` only to a directory containing `agents/BOSS.md` and the matching `config/team.toml`. For a wheel, install it normally into a virtual environment; `pip --target` relocates data resources outside the standard prefix searched by the runtime.

`pi2x config` reports non-secret effective settings. Unknown TOML keys are ignored; check [Configuration](CONFIGURATION.md) for keys actually consumed.

## VS Code extension

Install the included `pi2x IDE Model Bridge-1.0.0.vsix` with `code --install-extension "pi2x IDE Model Bridge-1.0.0.vsix"`. Confirm the `pi2x.pi2x-ide-model-bridge` ID with `code --list-extensions --show-versions`, then run **Developer: Reload Window** if the current window still shows stale extension metadata. The extension provides model access only; the `pi2x` CLI continues to run workflows.

## Permissions and optional tools

- **Workspace write denied:** check `[team].write_enabled`, permission level, `PI2X_WRITES_ENABLED=true`, and `PI2X_WRITES_CONSENT=I_ALLOW_WORKSPACE_WRITES`.
- **Command denied:** check `extended-execution`, command allowlist, and the separate command consent variables. Commands use an allowlist and are not sandboxed from OS permissions.
- **Browser unavailable:** install `.[browser]`, install Chromium with `python -m playwright install chromium`, enable `[security].browser_enabled`, and set the browser consent value. Remote origins require network policy and exact allowlisting.
- **Desktop unavailable:** install `.[desktop]`, use an interactive supported desktop, and enable the explicit GUI flags. Headless/CI environments generally cannot perform real GUI automation.
- **MCP server/tool unavailable:** distinguish PI²: X's own `pi2x mcp` server from external MCP client commands. External clients require enabled server configuration, connection consent, allowed tools, and separate tool consent.

## Interrupted workflows and processes

Resume with the reported session ID using `pi2x session resume SESSION_ID`. Inspect the current worktree and checkpoint before trusting saved state. Normal shutdown attempts to stop processes PI²: X started. After forced termination or OS crash, inspect `.pi2x/processes/` and the OS process list before resuming.

## Memory/database issues

Project state lives under `.pi2x/`. Back up `memory.db` before manual repair or migration. Use `pi2x memory backup --out PATH` and `pi2x memory migrate` where appropriate. Do not delete the state directory as a troubleshooting shortcut; it contains checkpoints and work history as well as notes.