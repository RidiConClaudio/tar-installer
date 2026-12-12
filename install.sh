#!/usr/bin/env bash
# Universal one-line installer for TarInstaller (works across Linux distros, no git required).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/RidiConClaudio/tar-installer/main/install.sh | bash
set -euo pipefail

REPO="RidiConClaudio/tar-installer"
REF="${TAR_INSTALLER_REF:-main}"
ARCHIVE_URL="https://github.com/${REPO}/archive/${REF}.tar.gz"

TMP_DIR="$(mktemp -d -t tar-installer-install.XXXXXX)"
cleanup() {
    rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "Downloading TarInstaller (${REF}) from GitHub..."
ARCHIVE_FILE="$TMP_DIR/tar-installer.tar.gz"

if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$ARCHIVE_URL" -o "$ARCHIVE_FILE"
elif command -v wget >/dev/null 2>&1; then
    wget -qO "$ARCHIVE_FILE" "$ARCHIVE_URL"
else
    echo "Error: either 'curl' or 'wget' is required to download TarInstaller." >&2
    exit 1
fi

tar -xzf "$ARCHIVE_FILE" -C "$TMP_DIR"
SRC_DIR="$(find "$TMP_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1)"

if [[ -z "$SRC_DIR" || ! -f "$SRC_DIR/setup.sh" ]]; then
    echo "Error: downloaded archive does not contain setup.sh." >&2
    exit 1
fi

bash "$SRC_DIR/setup.sh"
