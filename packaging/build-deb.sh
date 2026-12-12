#!/usr/bin/env bash
# Build a Debian/Ubuntu/Linux Mint .deb package for TarInstaller.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VERSION="${1:-$(python3 -c "import re; print(re.search(r'__version__\s*=\s*\"([^\"]+)\"', open('$ROOT_DIR/tar_installer/__init__.py').read()).group(1))")}"
PKG_NAME="tar-installer"
OUT_DIR="$ROOT_DIR/dist"
MIME_TYPES="application/x-compressed-tar;application/x-xz-compressed-tar;application/x-bzip2-compressed-tar;application/x-zstd-compressed-tar;application/x-tar;"

STAGE="$(mktemp -d -t tar-installer-deb.XXXXXX)"
trap 'rm -rf "$STAGE"' EXIT

PKG_ROOT="$STAGE/${PKG_NAME}_${VERSION}_all"
mkdir -p \
    "$PKG_ROOT/DEBIAN" \
    "$PKG_ROOT/usr/bin" \
    "$PKG_ROOT/usr/lib/$PKG_NAME" \
    "$PKG_ROOT/usr/share/applications" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$PKG_ROOT/usr/share/kio/servicemenus" \
    "$PKG_ROOT/usr/share/nemo/actions" \
    "$PKG_ROOT/usr/share/doc/$PKG_NAME"

# Copy Python package (excluding __pycache__)
cp -r "$ROOT_DIR/tar_installer" "$PKG_ROOT/usr/lib/$PKG_NAME/tar_installer"
find "$PKG_ROOT/usr/lib/$PKG_NAME" -name "__pycache__" -type d -exec rm -rf {} +
find "$PKG_ROOT/usr/lib/$PKG_NAME" -name "*.pyc" -delete

cp "$ROOT_DIR/assets/tar-installer.svg" "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/tar-installer.svg"
cp "$ROOT_DIR/LICENSE" "$PKG_ROOT/usr/share/doc/$PKG_NAME/copyright"

cat > "$PKG_ROOT/usr/bin/tar-installer" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/usr/lib/tar-installer${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m tar_installer "$@"
EOF
chmod 755 "$PKG_ROOT/usr/bin/tar-installer"

cat > "$PKG_ROOT/usr/share/applications/tar-installer.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=TarInstaller
GenericName=Archive Installer
GenericName[it]=Installer di archivi .tar.gz
Comment=Install and manage applications from .tar.gz / .tar.* archives
Comment[it]=Installa e gestisci applicazioni da archivi .tar.gz / .tar.*
Exec=/usr/bin/tar-installer %f
Icon=tar-installer
Terminal=false
Categories=Utility;Archiving;
MimeType=$MIME_TYPES
StartupWMClass=tar-installer
EOF
chmod 644 "$PKG_ROOT/usr/share/applications/tar-installer.desktop"

cat > "$PKG_ROOT/usr/share/kio/servicemenus/tar-installer.desktop" <<EOF
[Desktop Entry]
Type=Service
MimeType=$MIME_TYPES
Actions=installTarArchive;
X-KDE-MaxNumberOfUrls=1

[Desktop Action installTarArchive]
Name=Install Archive with TarInstaller
Name[it]=Installa archivio con TarInstaller
Icon=tar-installer
Exec=/usr/bin/tar-installer %f
EOF
chmod 755 "$PKG_ROOT/usr/share/kio/servicemenus/tar-installer.desktop"

cat > "$PKG_ROOT/usr/share/nemo/actions/tar-installer.nemo_action" <<EOF
[Nemo Action]
Active=true
Name=Install Archive with TarInstaller
Name[it]=Installa archivio con TarInstaller
Comment=Inspect and install this .tar archive with TarInstaller
Comment[it]=Analizza e installa questo archivio .tar con TarInstaller
Exec=/usr/bin/tar-installer %F
Icon-Name=tar-installer
Selection=s
Mimetypes=$MIME_TYPES
EOF
chmod 644 "$PKG_ROOT/usr/share/nemo/actions/tar-installer.nemo_action"

INSTALLED_SIZE="$(du -sk "$PKG_ROOT/usr" | awk '{print $1}')"

cat > "$PKG_ROOT/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $INSTALLED_SIZE
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtsvg
Recommends: zstd, xdg-utils
Maintainer: RidiConClaudio <356578435+RidiConClaudio@users.noreply.github.com>
Homepage: https://github.com/RidiConClaudio/tar-installer
Description: Graphical (PyQt6) & CLI installer for .tar.gz / .tar.* archives
 TarInstaller inspects, installs, and cleanly uninstalls Linux applications
 packaged as .tar.gz, .tar.xz, .tar.bz2, .tar.zst, and .tar archives.
 Includes automatic ELF CPU architecture compatibility checks, safe extraction,
 dependency verification (ldd), and desktop/file-manager integration.
EOF

cat > "$PKG_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
exit 0
EOF
chmod 755 "$PKG_ROOT/DEBIAN/postinst"

cp "$PKG_ROOT/DEBIAN/postinst" "$PKG_ROOT/DEBIAN/postrm"
chmod 755 "$PKG_ROOT/DEBIAN/postrm"

mkdir -p "$OUT_DIR"
OUT_DEB="$OUT_DIR/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$PKG_ROOT" "$OUT_DEB"
echo "Built: $OUT_DEB"
