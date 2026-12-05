# Security Policy

> Applies to project version 1.0.0.

## Project status and scope

PI²: X is a local-first CLI engineering runtime with a Textual terminal interface and an optional MCP adapter. The Python process can inspect and, when explicitly enabled, write project files. Command execution and desktop automation are separate opt-in capabilities.

Native IDE agent profiles, editor plugins, generated editor configurations, and a graphical desktop dashboard are not part of the current architecture. The TUI is a terminal application; it is not the optional desktop automation adapter.

This policy applies to the CLI source tree and packaged runtime. It is not a security certification or a promise that a model provider, adapter, or third-party project is secure.

## Reporting a vulnerability

Do not publish exploitable details, credentials, private project files, or personal data in a public issue.

Use GitHub's private vulnerability reporting for this repository if enabled. Otherwise, contact the maintainer privately through the contact method on the maintainer's GitHub profile. Include the affected version, operating system, configuration, impact, and concise reproduction steps or a minimal proof of concept. Do not send secrets or unrelated private data.

## Security model and boundaries

### CLI, TUI, and MCP runtime

- `PI2X_WORKSPACE` selects the project root. File paths are resolved and rejected if they escape that root.
- Workspace writes require both `write_enabled = true` in project configuration and `PI2X_WRITES_ENABLED=true` plus `PI2X_WRITES_CONSENT=I_ALLOW_WORKSPACE_WRITES` in the process environment.
- Common sensitive filenames and locations are filtered from listings and blocked from direct read/write. This is a filename/path filter, not comprehensive secret detection.
- Command execution is disabled unless both `PI2X_COMMANDS_ENABLED=true` and `PI2X_COMMANDS_CONSENT=I_ALLOW_WORKSPACE_COMMANDS` are present.
- Tool permissions use `read-only`, `workspace-editing`, `extended-execution`, and `privileged` levels. Writes, commands, desktop automation, and browser automation have separate gates; the default configured level is read-only.
- `[security].approval_required` selects which capabilities require their explicit consent flags. `privileged_operation` always requires approval and is not exposed as a general-purpose runtime tool.
- Workspace paths can be narrowed with `[security].allowed_directories`; command names are governed by a configurable allowlist intersected with runtime validation.
- Permission and workspace/process decisions are appended to `.pi2x/audit.jsonl`. The log avoids command arguments, but paths and executable names may still reveal project metadata.
- When an enabled, approval-gated capability is attempted without consent, the audit log records a pending `approval_request` followed by the denied operation. The request record does not grant permission; the action remains blocked until the required process-level consent is configured and the operation is retried.
- External MCP clients are disabled by default. A server must be enabled in config, connection consent must be present, each executable tool must be explicitly allowlisted, and tool calls require separate consent by default. Tool schemas are validated before use and calls are audited.
- Configured MCP stdio commands execute with PI²: X's OS permissions. Streamable HTTP MCP servers require HTTPS, network enablement, and an exact origin allowlist. A successful connection is not a trust or isolation boundary.
- With network disabled, recognized package-manager/network commands and browser requests outside loopback are blocked. This is not a network sandbox: Python and other allowed project code can still open sockets unless the OS/network environment prevents it.
- When enabled, commands use a fixed executable allowlist, are launched with `shell=False`, reject common shell operators, and have bounded timeouts. Python, package managers, build tools, and test tools can still execute project code with the permissions of the PI²: X process. This is not an OS sandbox.
- The adapter blocks selected destructive Git commands through its command tool. This is not a general Git safety policy; host-level and other-process actions remain outside that guard.
- The runtime can start allowlisted local processes and wait for a loopback readiness URL. By default, processes started by a workflow are terminated at workflow shutdown; `shutdown_behavior = "keep"` opts out.
- Child process handles are managed for the life of the runtime. An abrupt OS/process termination can leave a child process running; inspect `.pi2x/processes/` and the OS process list after an unclean shutdown.
- The optional `PI2X_PROVIDER_FACTORY` imports and executes a Python adapter. Review adapter source and dependencies before configuring it. The bundled Chat Completions-compatible adapter sends prompts and tool schemas to the explicitly configured endpoint. Use HTTPS for remote endpoints and keep bearer API keys in the host's secret environment, never in source control. PI²: X does not automatically load project `.env` files.
- Workflow notes and checkpoints are stored under `.pi2x/`. Do not put credentials or sensitive personal data there. Tool evidence has limited redaction and is not a secure secret store.
- Semantic memory embeddings are sent only to a loopback Ollama endpoint; PI²: X does not download embedding models. Cross-project memory is opt-in via `PI2X_GLOBAL_MEMORY_PATH` and contains only explicitly published verified notes. Protect and back up that file as user data; unpublishing a source project removes that project's global copy from retrieval.

### Desktop automation

- Desktop control is disabled unless both `PI2X_GUI_ENABLED=true` and `PI2X_GUI_CONSENT=I_ALLOW_LOCAL_GUI_AUTOMATION` are set.
- The adapter can launch applications and send bounded pointer/keyboard actions. This is broad control of the current desktop, not an isolation boundary.
- Screenshots may contain private information. They can be returned to the configured provider for visual inspection and are also saved in the workspace.
- Use a dedicated test account and disposable VM or sandbox. Do not expose credentials, personal accounts, production systems, or sensitive windows to the automation session.

## Secure-use guidance

- Treat source files, generated plans, issue text, external documents, and tool output as untrusted input.
- Trusted user/runtime instructions, project instructions, and untrusted repository/tool content are distinguished in prompts and tool boundaries, but this is not a formal information-flow sandbox. Review prompt-injection risk before enabling writes or command execution.
- Keep the configured workspace limited to the project being worked on.
- Review diffs, provider adapters, MCP configuration, and command requests before use.
- Keep API keys and credentials in an approved local secret mechanism; never commit them in source, agent files, memory, logs, or test data.
- For untrusted projects, use a non-admin account and disposable worktree/VM. Do not rely on PI²: X's path checks or command allowlist as a replacement for OS-level isolation.
- Require human approval for consequential external actions, publishing, deployment, production changes, and irreversible operations.

## Verification notes

Security tests do not prove the absence of vulnerabilities. Provider services, custom adapters, MCP hosts, desktop permissions, and target-project code must be assessed in their actual environments. See [verification guidance](docs/VERIFICATION_PROTOCOL.md) and [desktop testing](docs/DESKTOP_TESTING.md).
