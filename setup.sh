#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$HOME/.local/bin"
BASE_DIR="$XDG_DATA_HOME/tar-installer"
RUNTIME_DIR="$BASE_DIR/runtime"
VENV_DIR="$BASE_DIR/venv"

distro_pyqt6_hint() {
    local ids=""
    if [[ -f /etc/os-release ]]; then
        ids="$(grep -E '^(ID|ID_LIKE)=' /etc/os-release | cut -d= -f2- | tr -d '"' | tr '[:upper:]' '[:lower:]')"
    fi
    if [[ "$ids" =~ (arch|cachyos|manjaro|endeavouros|garuda) ]]; then
        echo "sudo pacman -S --needed python-pyqt6"
    elif [[ "$ids" =~ (debian|ubuntu|linuxmint|pop|elementary|zorin|kali|mx) ]]; then
        echo "sudo apt update && sudo apt install -y python3-pyqt6 python3-pyqt6.qtsvg"
    elif [[ "$ids" =~ (fedora|rhel|centos|rocky|almalinux|nobara|bazzite) ]]; then
        echo "sudo dnf install -y python3-pyqt6"
    elif [[ "$ids" =~ (opensuse|suse) ]]; then
        echo "sudo zypper install -y python3-qt6"
    else
        echo "Install PyQt6 using your distro package manager (or python3-venv + pip)."
    fi
}

echo "Installing TarInstaller..."

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required (>= 3.10) but was not found." >&2
    exit 1
fi

if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Error: Python 3.10 or newer is required (found $(python3 --version))." >&2
    exit 1
fi

# Choose Python interpreter: prefer system python3 if PyQt6 is already installed,
# otherwise automatically set up an isolated virtualenv with PyQt6 (PEP 668 safe).
PYTHON_BIN="$(command -v python3)"
if "$PYTHON_BIN" -c "import PyQt6.QtWidgets" >/dev/null 2>&1; then
    echo "Using system Python with PyQt6 ($PYTHON_BIN)."
elif [[ -x "$VENV_DIR/bin/python" ]] && "$VENV_DIR/bin/python" -c "import PyQt6.QtWidgets" >/dev/null 2>&1; then
    PYTHON_BIN="$VENV_DIR/bin/python"
    echo "Using existing TarInstaller virtualenv ($PYTHON_BIN)."
else
    echo "PyQt6 not found in system Python; setting up isolated virtualenv in $VENV_DIR..."
    mkdir -p "$BASE_DIR"
    VENV_OK=0
    if command -v uv >/dev/null 2>&1; then
        if uv venv "$VENV_DIR" >/dev/null 2>&1 && uv pip install --python "$VENV_DIR/bin/python" PyQt6 >/dev/null 2>&1; then
            VENV_OK=1
        fi
    fi
    if [[ "$VENV_OK" -eq 0 ]]; then
        if python3 -m venv "$VENV_DIR" >/dev/null 2>&1 && "$VENV_DIR/bin/pip" install --quiet --prefer-binary PyQt6; then
            VENV_OK=1
        fi
    fi
    if [[ "$VENV_OK" -eq 1 ]]; then
        PYTHON_BIN="$VENV_DIR/bin/python"
        echo "Installed PyQt6 into isolated virtualenv."
    else
        rm -rf "$VENV_DIR"
        echo "" >&2
        echo "Error: Could not find or install PyQt6 automatically." >&2
        echo "Please install PyQt6 via your system package manager and re-run setup.sh:" >&2
        echo "  $(distro_pyqt6_hint)" >&2
        exit 1
    fi
fi

mkdir -p "$BIN_DIR" "$RUNTIME_DIR"

# Copy runtime package and icon into user home (independent from source directory / external drives)
rm -rf "$RUNTIME_DIR/tar_installer" "$RUNTIME_DIR/assets"
cp -r "$SCRIPT_DIR/tar_installer" "$RUNTIME_DIR/tar_installer"
mkdir -p "$RUNTIME_DIR/assets"
cp "$SCRIPT_DIR/assets/tar-installer.svg" "$RUNTIME_DIR/assets/tar-installer.svg"

# Executable wrapper in ~/.local/bin/tar-installer
cat > "$BIN_DIR/tar-installer" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$RUNTIME_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$PYTHON_BIN" -m tar_installer "\$@"
EOF
chmod 755 "$BIN_DIR/tar-installer"

# Register desktop app menu + file manager context menus (Dolphin, Nemo, Nautilus, Caja)
PYTHONPATH="$RUNTIME_DIR" "$PYTHON_BIN" -c \
    "from tar_installer.desktop_integration import install_desktop_integration; \
     paths = install_desktop_integration('$BIN_DIR/tar-installer'); \
     print('\n'.join('  ' + p for p in paths))"

echo ""
echo "TarInstaller installed successfully!"
echo "  Command: $BIN_DIR/tar-installer"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    echo ""
    echo "Note: $BIN_DIR is not currently in your PATH."
    echo "The application menu and file manager right-click menu work immediately."
    echo "To run 'tar-installer' from the terminal, add this line to ~/.bashrc or ~/.zshrc:"
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi
