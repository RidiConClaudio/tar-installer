#!/usr/bin/env bash
set -euo pipefail

XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
BIN_DIR="$HOME/.local/bin"

echo "Removing TarInstaller (user-installed apps remain intact in $XDG_DATA_HOME/tar-installer/apps)..."

rm -f "$BIN_DIR/tar-installer"
rm -f "$XDG_DATA_HOME/applications/tar-installer.desktop"
rm -f "$XDG_DATA_HOME/kio/servicemenus/tar-installer.desktop"
rm -f "$XDG_DATA_HOME/kservices5/ServiceMenus/tar-installer.desktop"
rm -f "$XDG_DATA_HOME/nemo/actions/tar-installer.nemo_action"
rm -f "$XDG_DATA_HOME/nautilus/scripts/Install with TarInstaller"
rm -f "$XDG_CONFIG_HOME/caja/scripts/Install with TarInstaller"
rm -f "$XDG_DATA_HOME/icons/hicolor/scalable/apps/tar-installer.svg"
rm -rf "$XDG_DATA_HOME/tar-installer/runtime"
rm -rf "$XDG_DATA_HOME/tar-installer/venv"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$XDG_DATA_HOME/applications" || true
command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true
command -v kbuildsycoca5 >/dev/null 2>&1 && kbuildsycoca5 >/dev/null 2>&1 || true

echo "TarInstaller removed."
