# Installation

## Requirements

- Python 3.11 or newer.
- A model provider is required for model-backed workflows. Agent listing, configuration inspection, and local memory commands do not require a provider.
- Use a virtual environment to keep PI²: X's dependencies separate from other Python installations.

## Install from a source checkout

PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## One-click Windows setup

Run `dist/PI2X-Setup-1.0.0.exe`. It extracts a bundled copy of this project, checks the extension manifest, then prompts for the install directory and optional capabilities. The default install location is `%LOCALAPPDATA%\Programs\PI2X`. It creates a private Python virtual environment, installs PI²: X and its required dependencies, compiles the Python sources, verifies the CLI version and 62-agent registry, adds a `pi2x` command shim to the user PATH, and installs the included VS Code extension when VS Code is available. Setup opens VS Code to activate the extension and waits for its local bridge configuration. When that configuration is ready, Provider Setup selects the VS Code bridge by default, so you can fetch available models directly.

If Python 3.11+ is missing, the installer can offer to install Python 3.12 with `winget`. If VS Code is missing, it can offer a per-user VS Code installation; decline that option and the CLI still completes, with extension installation instructions printed. If the bridge is not ready after setup, open VS Code and run **PI²: X: Start IDE Model Bridge** from the Command Palette; reload VS Code if the command is unavailable. Then reopen Provider Setup and fetch models. VS Code must expose at least one chat model for Fetch VS Code models to return results. Optional browser testing (including Chromium), desktop automation, and external MCP schema validation are separate opt-ins. The installer does not enable workspace writes or other runtime permissions.

The setup requires an internet connection to install Python dependencies and any selected optional components. To build the executable from source on Windows, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_setup_exe.ps1`; it uses the Windows .NET Framework C# compiler and embeds the current source plus VSIX. Run `dist/PI2X-Setup-1.0.0.exe --validate` to test extraction and preflight without installing.

### Windows global command

From a source checkout, double-click `Install-pi2x.cmd` or run it from Command Prompt. It creates an isolated environment under `%LOCALAPPDATA%\Programs\PI2X`, installs this checkout and its dependencies, and adds a `pi2x` command shim to your user PATH. No administrator access is required. Open a new terminal after installation, then run:

```text
pi2x --version
pi2x tui
```

Run the same installer again after updating the checkout to refresh the global installation. To remove the installation and its PATH entry, run `Uninstall-pi2x.cmd`. The installer requires Python 3.11 or newer and an internet connection to install package dependencies.

## macOS per-user setup

From a source checkout, run the macOS installer in Terminal:

```bash
bash ./Install-pi2x.sh
```

It installs PI²: X and its required dependencies in `~/.local/share/pi2x/venv`, creates the `~/.local/bin/pi2x` command, checks the CLI and agent registry, and installs the included VS Code bridge when the `code` command is available. If needed, add the VS Code CLI from VS Code's Command Palette with **Shell Command: Install 'code' command in PATH**. The installer adds `~/.local/bin` to the default shell's startup file when it is not already on PATH; open a new terminal afterward. Python 3.11 or newer and internet access are required.

Optional components can be selected explicitly:

```bash
bash ./Install-pi2x.sh --browser
bash ./Install-pi2x.sh --desktop
bash ./Install-pi2x.sh --mcp-client
```

`--browser` installs Playwright and Chromium. `--desktop` installs GUI automation dependencies; macOS may require granting Accessibility and Screen Recording permissions before using GUI automation. `--mcp-client` installs external MCP JSON Schema validation. To remove the per-user CLI installation, run `bash ./Uninstall-pi2x.sh`; this leaves the VS Code extension and shell PATH entry in place.

## Install from source for development

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The editable install provides the `pi2x` and `pi2x-tui` commands. Check the active installation before troubleshooting command behavior:

```text
pi2x --version
pi2x agents list
python -m pi2x.cli --help
```

## Optional capabilities

Install only the extra needed for the current environment:

```bash
python -m pip install -e ".[browser]"
python -m playwright install chromium
```

```bash
python -m pip install -e ".[desktop]"
```

```bash
python -m pip install -e ".[mcp-client]"
```

Browser automation also requires an installed browser binary. Desktop automation depends on local GUI libraries, OS permissions, and an interactive desktop session. External MCP JSON Schema validation uses the `mcp-client` extra. These capabilities remain disabled until their separate configuration and consent requirements are met.

## Build distributions

From the repository root, build and validate reproducible wheel and source distributions:

```bash
python scripts/build_distributions.py --check-reproducible --output-dir dist
```

The build checks both artifacts with Twine and compares two builds by SHA-256. A successful source-tree command is not a substitute for installing the wheel and testing it outside the checkout; see [Development](DEVELOPMENT.md).

PI²: X does not automatically load `.env` files. Configure provider credentials through the process environment or an approved local secret manager. Continue with the [User Manual](USER_MANUAL.md) for provider setup and operation.