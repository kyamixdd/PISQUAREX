#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
    printf 'This installer is for macOS. Use Install-pi2x.cmd on Windows.\n' >&2
    exit 1
fi

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
install_root="$HOME/.local/share/pi2x"
bin_root="$HOME/.local/bin"
extras=()
install_extension=true

while (($#)); do
    case "$1" in
        --browser) extras+=(browser) ;;
        --desktop) extras+=(desktop) ;;
        --mcp-client) extras+=(mcp-client) ;;
        --no-vscode) install_extension=false ;;
        -h|--help)
            printf 'Usage: bash Install-pi2x.sh [--browser] [--desktop] [--mcp-client] [--no-vscode]\n'
            exit 0
            ;;
        *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done
extras_string="${extras[*]:-}"

python_command="$(command -v python3 || true)"
if [[ -z "$python_command" ]]; then
    printf 'Python 3.11 or newer is required. Install Python from python.org and rerun.\n' >&2
    exit 1
fi
if ! "$python_command" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
    printf 'Python 3.11 or newer is required; found %s.\n' "$($python_command --version 2>&1)" >&2
    exit 1
fi

venv_path="$install_root/venv"
mkdir -p "$install_root" "$bin_root"
if [[ ! -x "$venv_path/bin/python" ]]; then
    "$python_command" -m venv "$venv_path"
fi

package_spec="$project_root"
if ((${#extras[@]})); then
    extras_csv="$(IFS=,; printf '%s' "${extras[*]}")"
    package_spec="${project_root}[${extras_csv}]"
fi
"$venv_path/bin/python" -m pip install --upgrade --force-reinstall "$package_spec"
if [[ " $extras_string " == *" browser "* ]]; then
    "$venv_path/bin/python" -m playwright install chromium
fi

"$venv_path/bin/python" -m compileall -q "$project_root/src"
"$venv_path/bin/pi2x" --version
"$venv_path/bin/pi2x" agents list >/dev/null
ln -sfn "$venv_path/bin/pi2x" "$bin_root/pi2x"

if [[ "$install_extension" == true && -f "$project_root/pi2x IDE Model Bridge-1.0.0.vsix" ]]; then
    code_cli="$(command -v code || true)"
    for candidate in \
        "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code" \
        "$HOME/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"; do
        if [[ -z "$code_cli" && -x "$candidate" ]]; then code_cli="$candidate"; fi
    done
    if [[ -n "$code_cli" ]]; then
        "$code_cli" --install-extension "$project_root/pi2x IDE Model Bridge-1.0.0.vsix" --force
        if ! "$code_cli" --list-extensions | grep -Fxq 'pi2x.pi2x-ide-model-bridge'; then
            printf 'VS Code did not report the PI2X bridge after installation.\n' >&2
            exit 1
        fi
    else
        printf 'VS Code CLI not found; install the bridge later with:\n  code --install-extension "%s"\n' \
            "$project_root/pi2x IDE Model Bridge-1.0.0.vsix"
    fi
fi

printf '\nPI2X installed at %s\n' "$install_root"
if [[ ":$PATH:" != *":$bin_root:"* ]]; then
    profile_file="$HOME/.zprofile"
    if [[ "${SHELL##*/}" == bash ]]; then profile_file="$HOME/.bash_profile"; fi
    path_line="export PATH=\"$bin_root:\$PATH\""
    if ! grep -Fqx "$path_line" "$profile_file" 2>/dev/null; then
        printf '\n%s\n' "$path_line" >> "$profile_file"
    fi
    printf 'Added %s to %s. Open a new terminal to use pi2x.\n' "$bin_root" "$profile_file"
else
    printf 'Run pi2x --version to verify the command.\n'
fi