"""Motore di installazione sicura, registro JSON, verifica dipendenze e disinstallazione."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from .analyzer import (
    analyze_archive,
    normalize_tar_path,
    open_tar_archive,
    parse_elf_header,
    slugify,
)
from .i18n import tr
from .models import (
    ArchCompatibility,
    ArchiveAnalysis,
    InstalledApp,
    InstallOptions,
    InstallResult,
)

ProgressCallback = Callable[[int, str], None]


@dataclass
class TarInstallerPaths:
    """Percorsi usati da TarInstaller (sovrascrivibili nei test)."""

    base_dir: Path
    applications_dir: Path
    bin_dir: Path
    hicolor_dir: Path
    desktop_dir: Path

    @classmethod
    def default(cls) -> "TarInstallerPaths":
        home = Path.home()
        xdg_data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
        desktop_dir = resolve_desktop_dir(home)
        return cls(
            base_dir=xdg_data / "tar-installer",
            applications_dir=xdg_data / "applications",
            bin_dir=home / ".local" / "bin",
            hicolor_dir=xdg_data / "icons" / "hicolor",
            desktop_dir=desktop_dir,
        )

    @property
    def apps_dir(self) -> Path:
        return self.base_dir / "apps"

    @property
    def icons_store_dir(self) -> Path:
        return self.base_dir / "icons"

    @property
    def staged_dir(self) -> Path:
        return self.base_dir / "staged"

    @property
    def registry_file(self) -> Path:
        return self.base_dir / "registry.json"


def resolve_desktop_dir(home: Path | None = None) -> Path:
    return resolve_xdg_user_dir("DESKTOP", ("Desktop", "Scrivania"), home=home)


def resolve_downloads_dir(home: Path | None = None) -> Path:
    return resolve_xdg_user_dir("DOWNLOAD", ("Downloads", "Scaricati"), home=home)


def resolve_xdg_user_dir(
    xdg_name: str,
    fallbacks: tuple[str, ...],
    home: Path | None = None,
) -> Path:
    home = home or Path.home()
    try:
        out = subprocess.check_output(
            ["xdg-user-dir", xdg_name],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
        if out:
            p = Path(out)
            if p.is_dir():
                return p
    except Exception:
        pass
    for name in fallbacks:
        candidate = home / name
        if candidate.is_dir():
            return candidate
    return home


def format_bytes(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


def _force_rmtree(path: Path) -> None:
    def _on_exc(func, p, _exc):
        try:
            os.chmod(p, stat.S_IRWXU)
            func(p)
        except OSError:
            pass

    if path.exists() or path.is_symlink():
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_on_exc)
        else:
            shutil.rmtree(path, onerror=_on_exc)


def _dir_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fname in files:
            fpath = Path(root) / fname
            try:
                if not fpath.is_symlink():
                    total += fpath.stat().st_size
            except OSError:
                pass
    return total


def _desktop_exec_quote(path_str: str) -> str:
    """Quota un percorso secondo la specifica Freedesktop Desktop Entry Exec."""
    needs_quote = any(c in path_str for c in ' \t\n"\'\\><~|&;$*?#()`')
    if not needs_quote:
        return path_str
    escaped = (
        path_str.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("`", "\\`")
    )
    return f'"{escaped}"'


class AppRegistry:
    """Registro persistente JSON delle applicazioni installate."""

    def __init__(self, registry_file: Path):
        self.registry_file = registry_file

    def load_all(self) -> list[InstalledApp]:
        if not self.registry_file.is_file():
            return []
        try:
            raw = json.loads(self.registry_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        apps_raw = raw.get("apps", []) if isinstance(raw, dict) else []
        result: list[InstalledApp] = []
        for item in apps_raw:
            if isinstance(item, dict) and "app_id" in item:
                try:
                    result.append(InstalledApp.from_dict(item))
                except TypeError:
                    continue
        result.sort(key=lambda a: a.installed_at, reverse=True)
        return result

    def save_all(self, apps: list[InstalledApp]) -> None:
        self.registry_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "apps": [app.to_dict() for app in apps],
        }
        tmp = self.registry_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.registry_file)

    def get(self, app_id: str) -> InstalledApp | None:
        for app in self.load_all():
            if app.app_id == app_id:
                return app
        return None

    def upsert(self, app: InstalledApp) -> None:
        apps = [a for a in self.load_all() if a.app_id != app.app_id]
        apps.append(app)
        self.save_all(apps)

    def remove(self, app_id: str) -> InstalledApp | None:
        apps = self.load_all()
        removed = None
        remaining: list[InstalledApp] = []
        for a in apps:
            if a.app_id == app_id:
                removed = a
            else:
                remaining.append(a)
        self.save_all(remaining)
        return removed


def safe_extract_archive(
    archive_path: str | Path,
    dest_dir: Path,
    strip_root: str | None = None,
    progress_cb: ProgressCallback | None = None,
) -> list[str]:
    """Estrae l'archivio in dest_dir prevenendo path traversal, symlink escape e bit setuid."""
    warnings: list[str] = []
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    def _strip(p: str) -> str:
        if strip_root and p == strip_root:
            return ""
        if strip_root and p.startswith(strip_root + "/"):
            return p[len(strip_root) + 1 :]
        return p

    def _is_within_dest(target: Path) -> bool:
        try:
            target.resolve(strict=False).relative_to(dest_resolved)
            return True
        except ValueError:
            return False

    # Contiamo i membri in modo leggero oppure usiamo i byte letti se non conosciuti
    archive_size = max(1, Path(archive_path).stat().st_size)
    deferred_links: list[tuple[str, str, bool]] = []  # (rel_dest, linkname, is_symlink)
    extracted_count = 0

    with open_tar_archive(archive_path) as tf:
        while True:
            member = tf.next()
            if member is None:
                break

            cleaned, is_unsafe = normalize_tar_path(member.name)
            if is_unsafe or cleaned is None:
                warnings.append(tr("warn.unsafe_blocked", path=member.name))
                continue
            if not cleaned:
                continue

            rel = _strip(cleaned)
            if not rel:
                continue

            target = dest_resolved / rel
            if not _is_within_dest(target):
                warnings.append(tr("warn.outside_blocked", path=member.name))
                continue

            if member.isdev() or member.isfifo():
                warnings.append(tr("warn.special_file", path=rel))
                continue

            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                try:
                    safe_mode = (member.mode & 0o777) | 0o700
                    os.chmod(target, safe_mode)
                except OSError:
                    pass
                continue

            if member.issym():
                deferred_links.append((rel, member.linkname, True))
                continue

            if member.islnk():
                link_clean, link_unsafe = normalize_tar_path(member.linkname)
                if link_unsafe or not link_clean:
                    warnings.append(tr("warn.hardlink_unsafe", rel=rel, link=member.linkname))
                    continue
                deferred_links.append((rel, _strip(link_clean), False))
                continue

            if not member.isfile():
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink() or target.exists():
                target.unlink(missing_ok=True)

            src = tf.extractfile(member)
            if src is None:
                continue
            try:
                with open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, length=256 * 1024)
            finally:
                src.close()

            safe_mode = (member.mode & 0o777) | 0o600
            try:
                os.chmod(target, safe_mode)
            except OSError:
                pass

            extracted_count += 1
            if progress_cb and extracted_count % 5 == 0:
                pct = min(82, 10 + int((tf.offset / max(1, archive_size * 2.5)) * 72))
                progress_cb(pct, tr("prog.extracting", path=rel))

    # Apply symlinks and hardlinks safely within dest_dir
    for rel, linkname, is_sym in deferred_links:
        target = dest_resolved / rel
        if not _is_within_dest(target):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if is_sym:
            if os.path.isabs(linkname):
                warnings.append(tr("warn.symlink_abs", rel=rel, link=linkname))
                continue
            resolved_link = (target.parent / linkname).resolve(strict=False)
            if not _is_within_dest(resolved_link):
                warnings.append(tr("warn.symlink_escape", rel=rel, link=linkname))
                continue
            if target.is_symlink() or target.exists():
                target.unlink(missing_ok=True)
            os.symlink(linkname, target)
        else:
            src_target = dest_resolved / linkname
            if not _is_within_dest(src_target) or not src_target.exists():
                warnings.append(tr("warn.hardlink_invalid", rel=rel, link=linkname))
                continue
            if target.is_symlink() or target.exists():
                target.unlink(missing_ok=True)
            os.link(src_target, target)

    if progress_cb:
        progress_cb(85, tr("prog.extracted_count", count=extracted_count, dest=dest_dir))
    return warnings


def check_missing_libraries(executable_path: Path) -> list[str]:
    """Verifica con ldd se mancano librerie condivise .so per un binario ELF."""
    if not executable_path.is_file():
        return []
    try:
        with open(executable_path, "rb") as f:
            header = f.read(64)
        if parse_elf_header(header) is None:
            return []
    except OSError:
        return []

    if shutil.which("ldd") is None:
        return []

    try:
        env = dict(os.environ)
        env["LC_ALL"] = "C"
        proc = subprocess.run(
            ["ldd", str(executable_path)],
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
            check=False,
        )
    except Exception:
        return []

    missing: list[str] = []
    for line in proc.stdout.splitlines():
        if "not found" in line:
            lib = line.strip().split("=>")[0].strip()
            if lib:
                missing.append(lib)
    return missing


def refresh_desktop_caches(paths: TarInstallerPaths) -> None:
    """Aggiorna cache desktop e menu KDE Plasma (best-effort, non bloccante)."""
    if shutil.which("update-desktop-database") and paths.applications_dir.is_dir():
        subprocess.run(
            ["update-desktop-database", str(paths.applications_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    if shutil.which("gtk-update-icon-cache") and (paths.hicolor_dir / "index.theme").is_file():
        subprocess.run(
            ["gtk-update-icon-cache", "-f", "-t", str(paths.hicolor_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    for sycoca in ("kbuildsycoca6", "kbuildsycoca5"):
        if shutil.which(sycoca):
            subprocess.run(
                [sycoca],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            break


def install_archive(
    options: InstallOptions,
    analysis: ArchiveAnalysis | None = None,
    paths: TarInstallerPaths | None = None,
    progress_cb: ProgressCallback | None = None,
    refresh_caches: bool = True,
) -> InstallResult:
    """Installa un archivio .tar.* in modo pulito, isolato e completamente disinstallabile."""
    paths = paths or TarInstallerPaths.default()
    registry = AppRegistry(paths.registry_file)

    if analysis is None:
        if progress_cb:
            progress_cb(5, tr("prog.analyzing"))
        analysis = analyze_archive(options.archive_path)

    if (
        analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE
        and not options.allow_incompatible_arch
    ):
        raise RuntimeError(analysis.arch_message)

    app_id = slugify(options.app_id or options.app_name)
    if not app_id:
        raise ValueError(tr("err.invalid_id"))

    existing = registry.get(app_id)
    if existing is not None:
        if not options.overwrite_existing:
            raise FileExistsError(
                tr("err.already_installed", app_id=app_id, name=existing.app_name)
            )
        if progress_cb:
            progress_cb(8, tr("prog.removing_old", name=existing.app_name))
        uninstall_app(app_id, paths=paths, refresh_caches=False)

    install_dir = paths.apps_dir / app_id
    if install_dir.exists():
        _force_rmtree(install_dir)

    if progress_cb:
        progress_cb(10, tr("prog.safe_extract"))

    warnings = safe_extract_archive(
        archive_path=options.archive_path,
        dest_dir=install_dir,
        strip_root=analysis.common_root,
        progress_cb=progress_cb,
    )

    exec_rel = options.executable_rel_path.lstrip("/")
    if not exec_rel:
        _force_rmtree(install_dir)
        raise ValueError(tr("err.no_exec_selected"))

    executable_path = (install_dir / exec_rel).resolve(strict=False)
    try:
        executable_path.relative_to(install_dir.resolve())
    except ValueError as exc:
        _force_rmtree(install_dir)
        raise ValueError(tr("err.invalid_exec_path", path=exec_rel)) from exc

    if not executable_path.is_file():
        _force_rmtree(install_dir)
        raise FileNotFoundError(tr("err.exec_not_found_after", path=exec_rel))

    # Assicura permesso di esecuzione
    try:
        cur_mode = executable_path.stat().st_mode
        os.chmod(executable_path, cur_mode | 0o755)
    except OSError:
        pass

    # Installazione icona
    icon_paths: list[str] = []
    primary_icon: str | None = None
    if analysis.best_icon is not None:
        if progress_cb:
            progress_cb(88, tr("prog.icon"))
        ext = analysis.best_icon.ext
        paths.icons_store_dir.mkdir(parents=True, exist_ok=True)
        stored_icon = paths.icons_store_dir / f"{app_id}{ext}"
        stored_icon.write_bytes(analysis.best_icon.data)
        icon_paths.append(str(stored_icon))
        primary_icon = str(stored_icon)

        # Copia anche in hicolor per integrazione tema icone KDE
        if ext == ".svg":
            hicolor_target = paths.hicolor_dir / "scalable" / "apps" / f"tar-installer-{app_id}.svg"
            hicolor_target.parent.mkdir(parents=True, exist_ok=True)
            hicolor_target.write_bytes(analysis.best_icon.data)
            icon_paths.append(str(hicolor_target))
        elif ext == ".png":
            size = analysis.best_icon.size_hint
            bucket = min((16, 24, 32, 48, 64, 128, 256, 512), key=lambda s: abs(s - size))
            hicolor_target = (
                paths.hicolor_dir / f"{bucket}x{bucket}" / "apps" / f"tar-installer-{app_id}.png"
            )
            hicolor_target.parent.mkdir(parents=True, exist_ok=True)
            hicolor_target.write_bytes(analysis.best_icon.data)
            icon_paths.append(str(hicolor_target))

    # Symlink in ~/.local/bin
    bin_symlink_path: str | None = None
    if options.create_bin_symlink:
        if progress_cb:
            progress_cb(91, tr("prog.bin"))
        cmd_name = slugify(options.bin_command_name or app_id)
        paths.bin_dir.mkdir(parents=True, exist_ok=True)
        link_path = paths.bin_dir / cmd_name
        can_write_link = True
        if link_path.exists() or link_path.is_symlink():
            if link_path.is_symlink():
                try:
                    existing_target = link_path.resolve(strict=False)
                    if existing_target.is_relative_to(paths.apps_dir.resolve()):
                        link_path.unlink()
                    else:
                        can_write_link = False
                except Exception:
                    can_write_link = False
            else:
                can_write_link = False

        if can_write_link:
            os.symlink(executable_path, link_path)
            bin_symlink_path = str(link_path)
        else:
            warnings.append(tr("warn.bin_exists", cmd=cmd_name, bin_dir=paths.bin_dir))

    # Desktop entry
    desktop_file_path: str | None = None
    desktop_shortcut_path: str | None = None
    if options.create_menu_entry or options.create_desktop_shortcut:
        if progress_cb:
            progress_cb(94, tr("prog.desktop"))
        exec_line = _desktop_exec_quote(str(executable_path))
        if options.exec_args.strip():
            exec_line = f"{exec_line} {options.exec_args.strip()}"

        desktop_lines = [
            "[Desktop Entry]",
            "Version=1.0",
            "Type=Application",
            f"Name={options.app_name}",
            f"Comment={options.comment or tr('desktop.default_comment', archive=analysis.archive_name)}",
            f"Exec={exec_line}",
            f"Icon={primary_icon or 'application-x-executable'}",
            f"Terminal={'true' if options.terminal else 'false'}",
            f"Categories={options.category};",
            f"X-TarInstaller-AppId={app_id}",
        ]
        if options.startup_wm_class:
            desktop_lines.append(f"StartupWMClass={options.startup_wm_class}")
        desktop_content = "\n".join(desktop_lines) + "\n"

        if options.create_menu_entry:
            paths.applications_dir.mkdir(parents=True, exist_ok=True)
            df = paths.applications_dir / f"tar-installer-{app_id}.desktop"
            df.write_text(desktop_content, encoding="utf-8")
            os.chmod(df, 0o755)
            desktop_file_path = str(df)

        if options.create_desktop_shortcut:
            paths.desktop_dir.mkdir(parents=True, exist_ok=True)
            sc = paths.desktop_dir / f"{app_id}.desktop"
            sc.write_text(desktop_content, encoding="utf-8")
            os.chmod(sc, 0o755)
            desktop_shortcut_path = str(sc)

    # Controllo librerie mancanti (solo se architettura compatibile)
    missing_libs: list[str] = []
    if analysis.arch_compatibility in (
        ArchCompatibility.COMPATIBLE,
        ArchCompatibility.COMPATIBLE_32BIT,
    ):
        if progress_cb:
            progress_cb(97, tr("prog.ldd"))
        missing_libs = check_missing_libraries(executable_path)

    installed_app = InstalledApp(
        app_id=app_id,
        app_name=options.app_name,
        version=options.version,
        comment=options.comment,
        category=options.category,
        install_dir=str(install_dir),
        executable_path=str(executable_path),
        executable_rel_path=exec_rel,
        source_archive=str(Path(options.archive_path).expanduser().resolve()),
        installed_at=datetime.now().isoformat(timespec="seconds"),
        arch=(", ".join(analysis.detected_arches) if analysis.detected_arches else "noarch"),
        installed_size=_dir_size(install_dir),
        desktop_file=desktop_file_path,
        desktop_shortcut=desktop_shortcut_path,
        bin_symlink=bin_symlink_path,
        icon_paths=icon_paths,
        primary_icon=primary_icon,
        terminal=options.terminal,
    )
    registry.upsert(installed_app)

    if refresh_caches:
        refresh_desktop_caches(paths)

    if progress_cb:
        progress_cb(100, tr("prog.done"))

    return InstallResult(
        installed_app=installed_app,
        missing_libraries=missing_libs,
        warnings=warnings,
    )


def uninstall_app(
    app_id: str,
    paths: TarInstallerPaths | None = None,
    refresh_caches: bool = True,
) -> InstalledApp:
    """Disinstalla completamente un'app precedentemente installata da TarInstaller."""
    paths = paths or TarInstallerPaths.default()
    registry = AppRegistry(paths.registry_file)
    app = registry.get(app_id)
    if app is None:
        raise KeyError(tr("err.app_not_registered", app_id=app_id))

    # Rimuovi file registrati
    for file_path_str in [app.desktop_file, app.desktop_shortcut, app.bin_symlink, *app.icon_paths]:
        if not file_path_str:
            continue
        p = Path(file_path_str)
        try:
            if p.is_symlink() or p.is_file():
                p.unlink(missing_ok=True)
        except OSError:
            pass

    # Rimuovi cartella installazione verificando che stia dentro paths.apps_dir
    install_dir = Path(app.install_dir)
    try:
        install_dir.resolve(strict=False).relative_to(paths.apps_dir.resolve(strict=False))
        _force_rmtree(install_dir)
    except ValueError:
        # Sicurezza: non eliminare mai directory arbitrarie fuori da apps_dir
        pass

    registry.remove(app_id)

    if refresh_caches:
        refresh_desktop_caches(paths)

    return app


def stage_archive(
    archive_path: str | Path,
    analysis: ArchiveAnalysis,
    dest_dir: Path | None = None,
    paths: TarInstallerPaths | None = None,
) -> Path:
    """Estrae in modo sicuro l'archivio in una cartella (es. per sorgenti o script install.sh)."""
    paths = paths or TarInstallerPaths.default()
    if dest_dir is None:
        dest_dir = paths.staged_dir / analysis.app_slug
    if dest_dir.exists():
        _force_rmtree(dest_dir)
    safe_extract_archive(archive_path, dest_dir, strip_root=analysis.common_root)
    return dest_dir


def detect_distro_lib_search_hint() -> str:
    """Return a distro-appropriate package search command for missing shared libraries."""
    os_release = Path("/etc/os-release")
    ids: set[str] = set()
    if os_release.is_file():
        try:
            for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith(("ID=", "ID_LIKE=")):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    ids.update(tok.lower() for tok in val.split())
        except OSError:
            pass

    if ids & {"arch", "cachyos", "manjaro", "endeavouros", "garuda", "artix"}:
        return "pacman -F <library_name>"
    if ids & {"debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "kali", "mx"}:
        return "apt-file search <library_name>"
    if ids & {"fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "bazzite"}:
        return "dnf provides '*/<library_name>'"
    if ids & {"opensuse", "opensuse-tumbleweed", "opensuse-leap", "suse"}:
        return "zypper wp <library_name>"
    if "alpine" in ids:
        return "apk search -v <library_name>"
    if "nixos" in ids:
        return "nix-locate <library_name>"
    return "your distro package manager"


def _spawn_in_terminal(workdir: Path, shell_cmd: str) -> bool:
    """Launch an interactive bash command inside the first available Linux terminal emulator."""
    wd = str(workdir)
    candidates: list[tuple[str, list[str]]] = [
        ("konsole", ["konsole", "--workdir", wd, "-e", "bash", "-c", shell_cmd]),
        ("ptyxis", ["ptyxis", "--working-directory", wd, "--", "bash", "-c", shell_cmd]),
        ("kgx", ["kgx", "--working-directory", wd, "-e", "bash", "-c", shell_cmd]),
        ("gnome-terminal", ["gnome-terminal", "--working-directory", wd, "--", "bash", "-c", shell_cmd]),
        ("xfce4-terminal", ["xfce4-terminal", "--working-directory", wd, "-x", "bash", "-c", shell_cmd]),
        ("mate-terminal", ["mate-terminal", "--working-directory", wd, "-x", "bash", "-c", shell_cmd]),
        ("tilix", ["tilix", "--working-directory", wd, "-e", f"bash -c {shlex.quote(shell_cmd)}"]),
        ("kitty", ["kitty", "--directory", wd, "bash", "-c", shell_cmd]),
        ("alacritty", ["alacritty", "--working-directory", wd, "-e", "bash", "-c", shell_cmd]),
        ("foot", ["foot", "-D", wd, "bash", "-c", shell_cmd]),
        ("wezterm", ["wezterm", "start", "--cwd", wd, "--", "bash", "-c", shell_cmd]),
        ("ghostty", ["ghostty", f"--working-directory={wd}", "-e", "bash", "-c", shell_cmd]),
        ("x-terminal-emulator", ["x-terminal-emulator", "-e", "bash", "-c", f"cd {shlex.quote(wd)} && {shell_cmd}"]),
        ("xterm", ["xterm", "-e", f"cd {shlex.quote(wd)} && {shell_cmd}"]),
    ]
    for binary, argv in candidates:
        if shutil.which(binary):
            subprocess.Popen(argv, cwd=wd, start_new_session=True)
            return True
    return False


def launch_installed_app(app: InstalledApp) -> None:
    """Launch an installed application in a detached process."""
    exe = Path(app.executable_path)
    if not exe.is_file():
        raise FileNotFoundError(tr("err.exec_not_found", path=exe))
    if app.terminal:
        cmd = f"{shlex.quote(str(exe))}; echo ''; read -rp 'Press Enter to close...' _"
        if _spawn_in_terminal(exe.parent, cmd):
            return
    subprocess.Popen(
        [str(exe)],
        cwd=str(exe.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def open_in_file_manager(path: str | Path) -> None:
    target = str(Path(path).expanduser())
    for fm in ("xdg-open", "dolphin", "nautilus", "nemo", "thunar", "caja", "pcmanfm"):
        if shutil.which(fm):
            subprocess.Popen([fm, target], start_new_session=True)
            return


def launch_install_script_in_terminal(staged_dir: Path, script_rel_path: str, has_install_flag: bool) -> None:
    """Open the user's terminal emulator in the extracted folder with suggested script instructions."""
    script_path = (staged_dir / script_rel_path).resolve()
    try:
        os.chmod(script_path, script_path.stat().st_mode | 0o755)
    except OSError:
        pass

    suggested_cmd = f"./{script_rel_path} --install" if has_install_flag else f"./{script_rel_path}"
    h1 = shlex.quote(tr("konsole.header", dir=staged_dir))
    h2 = shlex.quote(tr("konsole.script", script=script_rel_path))
    h3 = shlex.quote(tr("konsole.suggested", cmd=suggested_cmd))
    h4 = shlex.quote(tr("konsole.hint", quoted=shlex.quote(script_rel_path)))
    banner = f"echo {h1}; echo {h2}; echo {h3}; echo {h4}; echo ''; exec bash"
    if not _spawn_in_terminal(staged_dir, banner):
        open_in_file_manager(staged_dir)
