# TarInstaller

*English | [Italiano](README.it.md)*

[![Cross-Distro CI](https://github.com/RidiConClaudio/tar-installer/actions/workflows/ci.yml/badge.svg)](https://github.com/RidiConClaudio/tar-installer/actions/workflows/ci.yml)

A native **PyQt6** graphical and CLI installer & uninstaller for `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2`, `.tar.zst`, and `.tar` archives on Linux, with automatic **ELF CPU architecture checks** and **right-click file manager integration** across major desktop environments.

## Screenshots

### Installing a compatible archive (`x86_64`)
![TarInstaller main screen with compatible x86_64 archive](assets/screenshots/install-compatible.png)

### Automatic incompatible architecture warning (`ARM64` on `x86_64`) & `install.sh` detection
![Incompatible architecture warning banner and install.sh detection](assets/screenshots/install-arch-warning.png)

### Managing and uninstalling installed apps
![Installed Apps tab with launch, folder access, and full uninstall](assets/screenshots/installed-apps.png)

## Installation

### 1. One-Line Install (Recommended — Works on Any Linux Distro)

No `git` needed. Automatically uses your system `PyQt6` or sets up an isolated virtual environment if missing:

```bash
curl -fsSL https://raw.githubusercontent.com/RidiConClaudio/tar-installer/main/install.sh | bash
```

### 2. Debian / Ubuntu / Linux Mint / Pop!_OS (`.deb` Package)

Download `tar-installer_*_all.deb` from the [GitHub Releases](https://github.com/RidiConClaudio/tar-installer/releases) page and double-click it (or install via terminal):

```bash
sudo apt install ./tar-installer_*_all.deb
```

### 3. Using `pipx` or `uv`

```bash
pipx install git+https://github.com/RidiConClaudio/tar-installer.git
tar-installer --setup-desktop
```

### 4. Arch Linux / CachyOS / Manjaro (`PKGBUILD`) or From Source

```bash
git clone https://github.com/RidiConClaudio/tar-installer.git
cd tar-installer
bash setup.sh        # or: cd packaging && makepkg -si
```

## Distro & Desktop Compatibility

Tested via CI on **Ubuntu (Python 3.10, 3.12, 3.13)**, **Fedora**, and **Arch Linux / CachyOS**:

| Desktop / File Manager | Integration |
| :--- | :--- |
| **KDE Plasma 5 & 6 (Dolphin)** | Right-click → *Install Archive with TarInstaller* + Application Menu |
| **Cinnamon / Linux Mint (Nemo)** | Right-click → *Install Archive with TarInstaller* + Application Menu |
| **GNOME / Ubuntu / Fedora (Nautilus)** | Right-click → *Scripts → Install with TarInstaller* + *Open With* + App Menu |
| **MATE (Caja)** | Right-click → *Scripts → Install with TarInstaller* + *Open With* + App Menu |
| **XFCE (Thunar) & other DEs** | Right-click → *Open With → TarInstaller* + Application Menu |

## Features

- **Automatic CPU architecture check**: inspects ELF binary headers inside the archive in a single streaming pass (without extracting it) and warns immediately about mismatches (e.g., an `ARM64 / aarch64` archive on an `x86_64` machine).
- **Smart archive detection**: automatically finds the application name, version, main executable, `.desktop` metadata, SVG/PNG icons, bundled `install.sh` scripts, `README` files, and source-code archives.
- **Clean, isolated, safe installation**: extracts to `~/.local/share/tar-installer/apps/<id>/` with path traversal (`../`), symlink escape, and setuid/setgid protection; creates the desktop menu entry, `~/.local/bin` command symlink, and optional Desktop shortcut.
- **Dependency check (`ldd`)**: reports missing shared `.so` libraries after installation with distro-appropriate package search commands (`pacman`, `apt-file`, `dnf`, `zypper`).
- **One-click full uninstall**: the **Installed Apps** tab lets you launch apps, open their install folder, or cleanly remove every file created during installation.
- **Universal `.tar.zst` support**: works on Python 3.10+ (native in Python 3.14+, automatic `zstandard` / `zstd` CLI fallback on older Python versions).
- **Bilingual UI (EN / IT)**: defaults to English, auto-detects system locale, and includes a live `EN / IT` switcher in the GUI and `--lang` flag in the CLI.

## Quick Usage

- **From your file manager**: right-click any `.tar.gz` / `.tar.*` archive → **Install Archive with TarInstaller** (or **Open With → TarInstaller**).
- **From the application menu**: open **TarInstaller** and drag & drop an archive into the window.
- **From the terminal**:
  ```bash
  tar-installer                           # open the GUI
  tar-installer /path/to/app.tar.gz       # open the GUI with the archive pre-analyzed
  tar-installer --inspect app.tar.gz      # inspect an archive from the CLI
  tar-installer --install app.tar.gz      # install directly from the CLI
  tar-installer --list                    # list installed apps
  tar-installer --uninstall <app-id>      # completely uninstall an app
  tar-installer --setup-desktop           # register desktop & file manager menus
  tar-installer --lang en                 # force language (en or it)
  ```

## Requirements

- Linux with **Python 3.10+**
- **PyQt6** (installed automatically by the `.deb` package, `pipx`, or `setup.sh` venv fallback; or install via your distro: `python-pyqt6` on Arch, `python3-pyqt6 python3-pyqt6.qtsvg` on Debian/Ubuntu, `python3-pyqt6` on Fedora, `python3-qt6` on openSUSE)
- `zstd` (optional, for `.tar.zst` archives on Python < 3.14)

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Uninstalling TarInstaller

```bash
curl -fsSL https://raw.githubusercontent.com/RidiConClaudio/tar-installer/main/uninstall-self.sh | bash
```
*(or `sudo apt remove tar-installer` if installed via `.deb`)*

## License

Distributed under the [MIT License](LICENSE).
