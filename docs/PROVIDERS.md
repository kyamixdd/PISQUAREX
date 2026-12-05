# Provider Configuration

## Contract

A provider is an object with a synchronous `chat(messages, tools=None, temperature=0.1) -> dict` method. The method returns an assistant message with `content`, optional `tool_calls`, optional `model`, and optional `usage`. The runtime calls synchronous providers in a worker thread and applies the workflow runtime limit. Streaming is not implemented by the bundled adapter or provider protocol.

The provider protocol is in `src/pi2x/providers/base.py`. The bundled adapter uses OpenAI Chat Completions-compatible request and tool-call shapes; compatibility depends on the selected endpoint implementing those shapes.

## Built-in adapter

Set the factory, endpoint, model, and optional key in the process environment. PowerShell:

```powershell
$env:PI2X_PROVIDER_FACTORY = "pi2x.providers.openai_compatible:create_provider"
$env:PI2X_CHAT_BASE_URL = "https://provider.example/v1"
$env:PI2X_CHAT_MODEL = "tool-capable-model"
$env:PI2X_CHAT_API_KEY = "<secret from your local secret manager>"
$env:PI2X_CHAT_TIMEOUT_SECONDS = "120"
pi2x run "Inspect and test the project"
```

`PI2X_CHAT_BASE_URL` and `PI2X_CHAT_MODEL` are required. The timeout defaults to 120 seconds and must be greater than zero and at most 600. Remote endpoints must use HTTPS; plain HTTP is accepted only for loopback hosts. Embedded URL credentials, query strings, and fragments are rejected. Responses are limited to 8 MiB. API keys are sent as bearer authorization and are not printed by `pi2x config`.

PI²: X does not load `.env` files. Do not put credentials in `config/team.toml`, shell history, source files, or agent prompts.

## Configure from the TUI

Choose **Provider setup** in the TUI sidebar to save an OpenAI-compatible base URL, model ID, optional API key, and timeout. The form validates the endpoint and model locally; it does not make a test request or incur model charges. The next workflow loads the saved profile unless `PI2X_PROVIDER_FACTORY` explicitly selects another adapter. Windows API keys are DPAPI-encrypted for the current user; Unix-like systems store credentials in a separate owner-only sidecar file. These user-local files are not an OS keychain and do not protect secrets from other processes running as that user. `PI2X_PROVIDER_SETTINGS` can override the default user settings path.

To use VS Code instead, choose **VS Code Language Model bridge**, fetch available models, select one of the returned IDs, and save. This uses the existing bridge configuration and its VS Code consent flow; no API key is entered in the TUI for this option. See [the bridge steps below](#use-a-model-already-available-in-vs-code).

## Use a model already available in VS Code

PI²: X can call models exposed to VS Code extensions through the stable VS Code Language Model API. This reuses VS Code's provider authentication; no provider API key is copied into PI²: X. Provider extensions must expose their models through that API. A provider being signed in to VS Code by itself does not guarantee its model is available to other extensions.

1. Open this repository in VS Code and press `F5` to launch **PI²: X IDE Model Bridge (Extension Host)**. The bridge starts on loopback only and uses a random local bearer token.
2. In the Extension Development Host window, open the Command Palette and run **PI²: X: Connect IDE Model**. Choose an available model and approve the short connection check when VS Code requests model access.
3. In that window's terminal, confirm the connection and start PI²: X:

```text
pi2x provider status
pi2x tui
```

The extension starts the loopback bridge when VS Code opens. If it is stopped, run **PI²: X: Start IDE Model Bridge**. Keep the VS Code window open while using the selected IDE provider. Model requests, including workspace context sent by the workflow, are subject to the selected provider's terms and VS Code's model access consent. VS Code's language-model API does not expose token-usage data uniformly, so IDE-provider calls may not have cost accounting.

To inspect models or switch the selection later, run `pi2x provider list`, then `pi2x provider use <model-id>`.

This integration lists models that `vscode.lm.selectChatModels()` makes available. GitHub Copilot, Gemini, ChatGPT, and other providers appear only when their VS Code integration exposes compatible chat models to extensions. It does not extract subscription credentials or bypass a provider's access controls. If a desired provider is absent, use its supported API through the OpenAI-compatible adapter or a custom `ChatProvider`.

The bridge protocol is localhost-only, requires a 256-bit random bearer token, limits request/response bodies, and never logs prompts. The token is stored in the user's application data directory so the Python CLI can authenticate to the bridge. Do not share that bridge configuration file.

## Custom adapters

Set `PI2X_PROVIDER_FACTORY` to `python.module:create_provider`. The importable factory must return an object whose `chat` attribute is callable. The adapter runs as Python code in the PI²: X process and has that process's permissions; review its source and dependencies.

## Optional routing

`RoutingProvider` can direct `plan`, `task`, and `recovery` calls to an optional lightweight adapter. Configure it with `PI2X_CHAT_LIGHT_BASE_URL`, `PI2X_CHAT_LIGHT_MODEL`, optional `PI2X_CHAT_LIGHT_API_KEY`, and `PI2X_MODEL_ROUTE` containing JSON such as `{"plan":"light","task":"default"}`. Without route configuration, calls go to the primary provider. Test each configured model for tool-call and response-format compatibility.

## Failure handling

Connection, timeout, HTTP, invalid JSON, malformed response, and oversized-response errors become sanitized `ProviderError` failures. Check endpoint reachability, URL scheme, model name, provider tool-call support, timeout, and response size. Never include API keys in diagnostic output or bug reports.