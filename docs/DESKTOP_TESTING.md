# Local Desktop GUI Testing (Optional and Consent-Gated)

PI²: X includes an optional desktop interaction adapter for testing applications on the local machine. It is separate from the TUI: the TUI is a terminal interface, while desktop automation can interact with a target application's visible desktop window.

Desktop control is disabled by default. It is broad access to the current desktop, not a sandbox.

## Install optional dependencies

```powershell
python -m pip install -e ".[desktop]"
```

For headless browser testing:

```powershell
python -m pip install -e ".[browser]"
python -m playwright install chromium
```

## Enable for a dedicated test session only

```powershell
$env:PI2X_GUI_ENABLED = "true"
$env:PI2X_GUI_CONSENT = "I_ALLOW_LOCAL_GUI_AUTOMATION"
$env:PI2X_PERMISSION_LEVEL = "extended-execution"
$env:PI2X_BROWSER_CONSENT = "I_ALLOW_BROWSER_AUTOMATION"
```

Restart the PI²: X process after setting the variables. Remove them after testing:

```powershell
Remove-Item Env:PI2X_GUI_ENABLED -ErrorAction SilentlyContinue
Remove-Item Env:PI2X_GUI_CONSENT -ErrorAction SilentlyContinue
Remove-Item Env:PI2X_PERMISSION_LEVEL -ErrorAction SilentlyContinue
```

## Available action types

- `desktop_launch`: launch a specific executable, not a shell launcher.
- `desktop_action` with `screenshot`: capture a screenshot in the workspace.
- `click`: click an explicit screen coordinate.
- `type`: type bounded text.
- `hotkey`: send a restricted set of common keys.
- `scroll`: scroll a bounded amount.
- `status`: report process exit/running state for applications launched by this workflow.
- `windows`: enumerate visible Windows windows and their bounds.

Desktop clicks remain coordinate-based; window enumeration is Windows-only and does not provide UI Automation control-tree inspection. A nonzero process exit is reported as a crash signal, not a diagnosis.

## Browser workflows

Set `[security].browser_enabled = true` and permission level to `extended-execution`. Loopback HTTP(S) origins are permitted; non-loopback origins require `network_enabled = true` and an exact `[security].allowed_browser_origins` entry. The browser request route enforces this origin policy, including redirects and subresources. Use `workspace_start_process` with a loopback `ready_url` to launch a local app server, then the `browser_*` tools to interact, assert page text, inspect diagnostics, change viewport, and capture screenshots. Starting local processes also requires command execution consent. Saving screenshots requires workspace-write configuration and consent.

PowerShell for a dedicated local browser-test process:

```powershell
$env:PI2X_PERMISSION_LEVEL = "extended-execution"
$env:PI2X_COMMANDS_ENABLED = "true"
$env:PI2X_COMMANDS_CONSENT = "I_ALLOW_WORKSPACE_COMMANDS"
$env:PI2X_WRITES_ENABLED = "true"
$env:PI2X_WRITES_CONSENT = "I_ALLOW_WORKSPACE_WRITES"
$env:PI2X_BROWSER_CONSENT = "I_ALLOW_BROWSER_AUTOMATION"
```

When the Python runtime captures a screenshot, it can return a downscaled image to the configured provider for visual inspection. The provider must support image content; otherwise visual interpretation is blocked and must be reported as such. Screenshots are also saved locally as evidence.

## Safer visual testing

For web UI, prefer Playwright with stable `data-testid` selectors, deterministic fixtures, screenshots, viewport matrices, and assertions for user-visible outcomes and console/network errors.

For native desktop applications, use a dedicated test account/data set, fixed display scale, repeatable launch state, screenshots before/after, and explicit interaction assertions. GUI testing can be blocked by OS permissions, locked screens, dialogs, display scaling, or missing dependencies; report BLOCKED rather than claiming success.

## Safety

Do not enable GUI control on an unattended machine or while sensitive applications are open. Do not use the automation session for passwords, banking, personal messages, production administration, or sensitive accounts. PyAutoGUI's fail-safe is enabled; moving the mouse to the top-left corner aborts PyAutoGUI actions.

Use a Windows Sandbox/VM or separate non-admin test account for higher-risk testing. Ask for approval before consequential actions. Screenshots can expose private information and are not proof of hidden application state.
