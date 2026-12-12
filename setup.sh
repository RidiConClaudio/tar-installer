#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$HOME/.local/bin"
RUNTIME_DIR="$XDG_DATA_HOME/tar-installer/runtime"
APPS_DESKTOP_DIR="$XDG_DATA_HOME/applications"
SERVICEMENUS_DIR="$XDG_DATA_HOME/kio/servicemenus"
ICON_DIR="$XDG_DATA_HOME/icons/hicolor/scalable/apps"

MIME_TYPES="application/x-compressed-tar;application/x-xz-compressed-tar;application/x-bzip2-compressed-tar;application/x-zstd-compressed-tar;application/x-tar;"

echo "Installing TarInstaller..."

mkdir -p "$BIN_DIR" "$RUNTIME_DIR" "$APPS_DESKTOP_DIR" "$SERVICEMENUS_DIR" "$ICON_DIR"

# Copy runtime package and icon into user home (independent from external drives)
rm -rf "$RUNTIME_DIR/tar_installer" "$RUNTIME_DIR/assets"
cp -r "$SCRIPT_DIR/tar_installer" "$RUNTIME_DIR/tar_installer"
mkdir -p "$RUNTIME_DIR/assets"
cp "$SCRIPT_DIR/assets/tar-installer.svg" "$RUNTIME_DIR/assets/tar-installer.svg"

# Icon
cp "$SCRIPT_DIR/assets/tar-installer.svg" "$ICON_DIR/tar-installer.svg"

# Executable wrapper in ~/.local/bin/tar-installer
cat > "$BIN_DIR/tar-installer" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$RUNTIME_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m tar_installer "\$@"
EOF
chmod 755 "$BIN_DIR/tar-installer"

# Desktop application menu entry
cat > "$APPS_DESKTOP_DIR/tar-installer.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=TarInstaller
GenericName=Archive Installer
GenericName[it]=Installer di archivi .tar.gz
Comment=Install and manage applications from .tar.gz / .tar.* archives
Comment[it]=Installa e gestisci applicazioni da archivi .tar.gz / .tar.*
Exec=$BIN_DIR/tar-installer %f
Icon=$ICON_DIR/tar-installer.svg
Terminal=false
Categories=Utility;Archiving;
MimeType=$MIME_TYPES
StartupWMClass=tar-installer
EOF
chmod 755 "$APPS_DESKTOP_DIR/tar-installer.desktop"

# Dolphin right-click Service Menu (KDE Plasma 6 / KF6)
cat > "$SERVICEMENUS_DIR/tar-installer.desktop" <<EOF
[Desktop Entry]
Type=Service
MimeType=$MIME_TYPES
Actions=installTarArchive;
X-KDE-MaxNumberOfUrls=1

[Desktop Action installTarArchive]
Name=Install Archive with TarInstaller
Name[it]=Installa archivio con TarInstaller
Icon=$ICON_DIR/tar-installer.svg
Exec=$BIN_DIR/tar-installer %f
EOF
chmod 755 "$SERVICEMENUS_DIR/tar-installer.desktop"

# Refresh desktop and KDE caches
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DESKTOP_DIR" || true
if command -v gtk-update-icon-cache >/dev/null 2>&1 && [[ -f "$XDG_DATA_HOME/icons/hicolor/index.theme" ]]; then
    gtk-update-icon-cache -f -t "$XDG_DATA_HOME/icons/hicolor" || true
fi
command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true

echo ""
echo "TarInstaller installed successfully!"
echo "  Command:       $BIN_DIR/tar-installer"
echo "  App menu:      $APPS_DESKTOP_DIR/tar-installer.desktop"
echo "  Dolphin menu:  $SERVICEMENUS_DIR/tar-installer.desktop"
echo "  Icon:          $ICON_DIR/tar-installer.svg"
