# PI²: X IDE Model Bridge

This VS Code extension exposes chat models already available through VS Code's Language Model API to the PI²: X CLI. Provider credentials remain owned by VS Code and are not passed to Python.

## Install from this checkout

From the repository root, install the packaged extension:

```powershell
code --install-extension "pi2x IDE Model Bridge-1.0.0.vsix"
```

The extension ID is `pi2x.pi2x-ide-model-bridge`. Its contributed commands are `pi2x.startIdeModelBridge`, `pi2x.connectIdeModel`, and `pi2x.stopIdeModelBridge`. Reload an already-open VS Code window after installation. The extension is a provider bridge only; planning, specialist execution, permissions, and memory remain in the `pi2x` runtime.

## Development

Open the PI²: X repository in VS Code, press F5, then choose **PI²: X IDE Model Bridge (Extension Host)**. The extension host starts an authenticated HTTP bridge bound only to `127.0.0.1`. Run **PI²: X: Connect IDE Model** to choose a model and approve the initial connection check.

In the extension host terminal:

```text
pi2x provider status
pi2x tui
```

To switch models later, run `pi2x provider list` and `pi2x provider use <model-id>`.

Only models exposed by `vscode.lm.selectChatModels()` are listed. The bridge does not read or extract provider credentials.
