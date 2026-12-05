#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
    printf 'This uninstaller is for macOS. Use Uninstall-pi2x.cmd on Windows.\n' >&2
    exit 1
fi

install_root="${PI2X_INSTALL_ROOT:-$HOME/.local/share/pi2x}"
bin_root="$HOME/.local/bin"
if [[ -L "$bin_root/pi2x" && "$(readlink "$bin_root/pi2x")" == "$install_root/venv/bin/pi2x" ]]; then
    rm "$bin_root/pi2x"
fi
rm -rf "$install_root"
printf 'PI2X was removed from %s. The VS Code extension and shell PATH entry were left unchanged.\n' "$install_root"