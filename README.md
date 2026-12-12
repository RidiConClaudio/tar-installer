# TarInstaller

*English | [Italiano](README.it.md)*

A native **PyQt6** graphical and CLI installer & uninstaller for `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2`, `.tar.zst`, and `.tar` archives on Linux, with **KDE Plasma / Dolphin** integration and automatic **ELF CPU architecture verification**.

## Screenshots

### Installing a compatible archive (`x86_64`)
![TarInstaller main screen with compatible x86_64 archive](assets/screenshots/install-compatible.png)

### Automatic incompatible architecture warning (`ARM64` on `x86_64`) & `install.sh` detection
![Incompatible architecture warning banner and install.sh detection](assets/screenshots/install-arch-warning.png)

### Managing and uninstalling installed apps
![Installed Apps tab with launch, folder access, and full uninstall](assets/screenshots/installed-apps.png)

## Features

- **Automatic CPU architecture check**: inspects ELF binary headers inside the archive in a single streaming pass (without extracting it) and warns immediately about mismatches (e.g., an `ARM64 / aarch64` archive on an `x86_64` machine).
- **Smart archive detection**: automatically finds the application name, version, main executable, `.desktop` metadata, SVG/PNG icons, bundled `install.sh` scripts, `README` files, and source-code archives.
- **Clean, isolated, safe installation**: extracts to `~/.local/share/tar-installer/apps/<id>/` with path traversal (`../`), symlink escape, and setuid/setgid protection; creates the desktop menu entry, `~/.local/bin` command symlink, and optional Desktop shortcut.
- **Dependency check (`ldd`)**: reports any missing shared `.so` libraries after installation.
- **One-click full uninstall**: the **Installed Apps** tab lets you launch apps, open their install directory, or cleanly remove every file created during installation.
- **Dolphin right-click integration (KDE Plasma 6)**: right-click any `.tar.gz` / `.tar.*` archive → **Install Archive with TarInstaller**.
- **Bilingual UI (EN / IT)**: defaults to English, auto-detects system locale, and includes a live `EN / IT` switcher in the GUI and `--lang` flag in the CLI.

## Requirements

- Linux with **Python 3.12+** (Python 3.14+ for native `.tar.zst` support in `tarfile`)
- **PyQt6** (e.g., `python-pyqt6` on Arch / CachyOS, `python3-pyqt6` on Debian / Ubuntu)
- KDE Plasma / Dolphin (optional, for the right-click context menu)

## Installation

```bash
git clone https://github.com/RidiConClaudio/tar-installer.git
cd tar-installer
bash setup.sh
```

## Quick Usage

- **From Dolphin**: right-click any `.tar.gz` / `.tar.*` archive → **Install Archive with TarInstaller**.
- **From the application menu**: open **TarInstaller** and drag & drop an archive into the window.
- **From the terminal**:
  ```bash
  tar-installer                           # open the GUI
  tar-installer /path/to/app.tar.gz       # open the GUI with the archive pre-analyzed
  tar-installer --inspect app.tar.gz      # inspect an archive from the CLI
  tar-installer --install app.tar.gz      # install directly from the CLI
  tar-installer --list                    # list installed apps
  tar-installer --uninstall <app-id>      # completely uninstall an app
  tar-installer --lang en                 # force language (en or it)
  ```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Uninstalling TarInstaller

```bash
bash uninstall-self.sh
```

## License

Distributed under the [MIT License](LICENSE).
