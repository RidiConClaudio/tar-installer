"""Desktop & file-manager integration helper (KDE Dolphin, Cinnamon Nemo, GNOME Nautilus, MATE Caja)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

MIME_TYPES = (
    "application/x-compressed-tar;"
    "application/x-xz-compressed-tar;"
    "application/x-bzip2-compressed-tar;"
    "application/x-zstd-compressed-tar;"
    "application/x-tar;"
)


def _find_packaged_svg() -> Path | None:
    candidates = [
        Path(__file__).resolve().parent / "data" / "tar-installer.svg",
        Path(__file__).resolve().parent.parent / "assets" / "tar-installer.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/tar-installer.svg"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def install_desktop_integration(exec_path: str | None = None) -> list[str]:
    """Install user-level desktop menu entry and file-manager context menus across Linux DEs."""
    home = Path.home()
    xdg_data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
    xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
    cmd_path = exec_path or shutil.which("tar-installer") or str(home / ".local" / "bin" / "tar-installer")

    installed: list[str] = []

    # Icon
    icon_target = xdg_data / "icons" / "hicolor" / "scalable" / "apps" / "tar-installer.svg"
    svg_src = _find_packaged_svg()
    if svg_src is not None:
        icon_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(svg_src, icon_target)
        installed.append(str(icon_target))
        icon_value = str(icon_target)
    else:
        icon_value = "tar-installer"

    # Standard Freedesktop application menu entry (GNOME, KDE, XFCE, Cinnamon, MATE, etc.)
    apps_dir = xdg_data / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    app_desktop = apps_dir / "tar-installer.desktop"
    app_desktop.write_text(
        f"""[Desktop Entry]
Version=1.0
Type=Application
Name=TarInstaller
GenericName=Archive Installer
GenericName[it]=Installer di archivi .tar.gz
Comment=Install and manage applications from .tar.gz / .tar.* archives
Comment[it]=Installa e gestisci applicazioni da archivi .tar.gz / .tar.*
Exec={cmd_path} %f
Icon={icon_value}
Terminal=false
Categories=Utility;Archiving;
MimeType={MIME_TYPES}
StartupWMClass=tar-installer
""",
        encoding="utf-8",
    )
    os.chmod(app_desktop, 0o755)
    installed.append(str(app_desktop))

    # KDE Dolphin (Plasma 6 / KF6 + Plasma 5 >= 5.85)
    dolphin_content = f"""[Desktop Entry]
Type=Service
MimeType={MIME_TYPES}
Actions=installTarArchive;
X-KDE-MaxNumberOfUrls=1

[Desktop Action installTarArchive]
Name=Install Archive with TarInstaller
Name[it]=Installa archivio con TarInstaller
Icon={icon_value}
Exec={cmd_path} %f
"""
    kio_dir = xdg_data / "kio" / "servicemenus"
    kio_dir.mkdir(parents=True, exist_ok=True)
    kio_file = kio_dir / "tar-installer.desktop"
    kio_file.write_text(dolphin_content, encoding="utf-8")
    os.chmod(kio_file, 0o755)
    installed.append(str(kio_file))

    if shutil.which("kbuildsycoca5") or (xdg_data / "kservices5").is_dir():
        kf5_dir = xdg_data / "kservices5" / "ServiceMenus"
        kf5_dir.mkdir(parents=True, exist_ok=True)
        kf5_file = kf5_dir / "tar-installer.desktop"
        kf5_file.write_text(dolphin_content, encoding="utf-8")
        os.chmod(kf5_file, 0o755)
        installed.append(str(kf5_file))

    # Cinnamon / Linux Mint (Nemo)
    if shutil.which("nemo") or (xdg_data / "nemo").is_dir():
        nemo_dir = xdg_data / "nemo" / "actions"
        nemo_dir.mkdir(parents=True, exist_ok=True)
        nemo_file = nemo_dir / "tar-installer.nemo_action"
        nemo_file.write_text(
            f"""[Nemo Action]
Active=true
Name=Install Archive with TarInstaller
Name[it]=Installa archivio con TarInstaller
Comment=Inspect and install this .tar archive with TarInstaller
Comment[it]=Analizza e installa questo archivio .tar con TarInstaller
Exec={cmd_path} %F
Icon-Name={icon_value}
Selection=s
Mimetypes={MIME_TYPES}
""",
            encoding="utf-8",
        )
        installed.append(str(nemo_file))

    # GNOME Files (Nautilus) script
    if shutil.which("nautilus") or (xdg_data / "nautilus").is_dir():
        nautilus_dir = xdg_data / "nautilus" / "scripts"
        nautilus_dir.mkdir(parents=True, exist_ok=True)
        nautilus_script = nautilus_dir / "Install with TarInstaller"
        nautilus_script.write_text(
            f'#!/usr/bin/env bash\nexec "{cmd_path}" "$1"\n',
            encoding="utf-8",
        )
        os.chmod(nautilus_script, 0o755)
        installed.append(str(nautilus_script))

    # MATE (Caja) script
    if shutil.which("caja") or (xdg_config / "caja").is_dir():
        caja_dir = xdg_config / "caja" / "scripts"
        caja_dir.mkdir(parents=True, exist_ok=True)
        caja_script = caja_dir / "Install with TarInstaller"
        caja_script.write_text(
            f'#!/usr/bin/env bash\nexec "{cmd_path}" "$1"\n',
            encoding="utf-8",
        )
        os.chmod(caja_script, 0o755)
        installed.append(str(caja_script))

    # Refresh desktop caches
    if shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(apps_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    hicolor_dir = xdg_data / "icons" / "hicolor"
    if shutil.which("gtk-update-icon-cache") and (hicolor_dir / "index.theme").is_file():
        subprocess.run(
            ["gtk-update-icon-cache", "-f", "-t", str(hicolor_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    for sycoca in ("kbuildsycoca6", "kbuildsycoca5"):
        if shutil.which(sycoca):
            subprocess.run([sycoca], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            break

    return installed
