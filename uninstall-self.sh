#!/usr/bin/env bash
set -euo pipefail

XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$HOME/.local/bin"

echo "Rimozione di TarInstaller (le app installate dall'utente restano intatte in $XDG_DATA_HOME/tar-installer/apps)..."

rm -f "$BIN_DIR/tar-installer"
rm -f "$XDG_DATA_HOME/applications/tar-installer.desktop"
rm -f "$XDG_DATA_HOME/kio/servicemenus/tar-installer.desktop"
rm -f "$XDG_DATA_HOME/icons/hicolor/scalable/apps/tar-installer.svg"
rm -rf "$XDG_DATA_HOME/tar-installer/runtime"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$XDG_DATA_HOME/applications" || true
command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true

echo "TarInstaller rimosso."
