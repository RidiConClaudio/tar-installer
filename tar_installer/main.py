"""Entry point CLI e GUI per TarInstaller."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import APP_NAME, __version__
from .analyzer import analyze_archive, format_arch_name, slugify
from .installer import (
    AppRegistry,
    TarInstallerPaths,
    format_bytes,
    install_archive,
    uninstall_app,
)
from .models import ArchCompatibility, InstallOptions


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tar-installer",
        description="Installer grafico e CLI per archivi .tar.gz / .tar.* su Linux/KDE.",
    )
    parser.add_argument(
        "archive",
        nargs="?",
        help="Percorso di un archivio .tar.gz / .tar.* da aprire nella GUI (o analizzare/installare via CLI).",
    )
    parser.add_argument(
        "--inspect",
        metavar="ARCHIVIO",
        help="Analizza un archivio da terminale senza aprire la GUI.",
    )
    parser.add_argument(
        "--install",
        metavar="ARCHIVIO",
        help="Installa un archivio direttamente da terminale.",
    )
    parser.add_argument(
        "--name",
        help="Nome applicazione personalizzato (solo con --install).",
    )
    parser.add_argument(
        "--exec",
        dest="exec_rel",
        help="Percorso relativo dell'eseguibile dentro l'archivio (solo con --install).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Sovrascrive un'installazione esistente con lo stesso ID (solo con --install).",
    )
    parser.add_argument(
        "--force-arch",
        action="store_true",
        help="Forza l'installazione anche se l'architettura CPU è incompatibile.",
    )
    parser.add_argument(
        "--no-menu",
        action="store_true",
        help="Non creare la voce nel menu applicazioni.",
    )
    parser.add_argument(
        "--no-bin",
        action="store_true",
        help="Non creare il comando in ~/.local/bin.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="Elenca le applicazioni installate da TarInstaller.",
    )
    parser.add_argument(
        "--uninstall",
        metavar="APP_ID",
        help="Disinstalla completamente un'applicazione per ID.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    return parser


def _cmd_inspect(archive_path: str) -> int:
    analysis = analyze_archive(archive_path)
    print(f"Archivio:      {analysis.archive_name} ({format_bytes(analysis.archive_size)})")
    print(f"App rilevata:  {analysis.app_name}" + (f" v{analysis.version}" if analysis.version else ""))
    print(f"Tipo:          {analysis.package_kind.value}")
    print(f"Sistema host:  {format_arch_name(analysis.host_arch)}")
    arches = ", ".join(analysis.detected_arches) if analysis.detected_arches else "nessuno"
    print(f"Archivio ELF:  {arches}")
    print(f"Compatibilità: {analysis.arch_compatibility.value} — {analysis.arch_message}")
    print(f"File totali:   {analysis.total_files} ({format_bytes(analysis.uncompressed_size)} estratti)")
    if analysis.recommended_executable:
        print(f"Eseguibile:    {analysis.recommended_executable}")
    if analysis.executables:
        print("Candidati eseguibili:")
        for c in analysis.executables[:10]:
            print(f"  - {c.display_label} (score={c.score})")
    if analysis.install_scripts:
        print("Script di installazione rilevati:")
        for sc in analysis.install_scripts:
            print(f"  - {sc.rel_path} (sudo={sc.uses_sudo}, --install={sc.has_install_flag})")
    if analysis.warnings:
        print("Avvisi:")
        for w in analysis.warnings:
            print(f"  ! {w}")
    return 0 if analysis.arch_compatibility != ArchCompatibility.INCOMPATIBLE else 2


def _cmd_install(args: argparse.Namespace) -> int:
    analysis = analyze_archive(args.install)
    exec_rel = args.exec_rel or analysis.recommended_executable
    if not exec_rel:
        print("Errore: nessun eseguibile rilevato. Specifica --exec <percorso_relativo>.", file=sys.stderr)
        return 1

    app_name = args.name or analysis.app_name
    app_id = slugify(app_name)
    options = InstallOptions(
        archive_path=analysis.archive_path,
        app_name=app_name,
        app_id=app_id,
        version=analysis.version,
        comment=analysis.comment,
        executable_rel_path=exec_rel,
        exec_args=analysis.exec_args,
        category=analysis.category,
        terminal=analysis.terminal_app,
        startup_wm_class=analysis.startup_wm_class,
        create_menu_entry=not args.no_menu,
        create_bin_symlink=not args.no_bin,
        bin_command_name=app_id,
        overwrite_existing=args.overwrite,
        allow_incompatible_arch=args.force_arch,
    )
    res = install_archive(options, analysis=analysis, progress_cb=lambda p, m: print(f"[{p:3d}%] {m}"))
    app = res.installed_app
    print(f"\nInstallato: {app.app_name} (ID: {app.app_id})")
    print(f"Cartella:   {app.install_dir}")
    print(f"Eseguibile: {app.executable_path}")
    if app.bin_symlink:
        print(f"Comando:    {app.bin_symlink}")
    if app.desktop_file:
        print(f"Menu KDE:   {app.desktop_file}")
    if res.missing_libraries:
        print("Librerie mancanti (ldd):")
        for lib in res.missing_libraries:
            print(f"  - {lib}")
    for w in res.warnings:
        print(f"Avviso: {w}")
    return 0


def _cmd_list() -> int:
    paths = TarInstallerPaths.default()
    apps = AppRegistry(paths.registry_file).load_all()
    if not apps:
        print("Nessuna applicazione installata tramite TarInstaller.")
        return 0
    for app in apps:
        ver = f" v{app.version}" if app.version else ""
        print(
            f"- {app.app_id}: {app.app_name}{ver} [{app.arch}] "
            f"({format_bytes(app.installed_size)}) -> {app.executable_path}"
        )
    return 0


def _cmd_uninstall(app_id: str) -> int:
    app = uninstall_app(app_id)
    print(f"Disinstallato completamente: {app.app_name} ({app.app_id})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.inspect:
            return _cmd_inspect(args.inspect)
        if args.install:
            return _cmd_install(args)
        if args.list:
            return _cmd_list()
        if args.uninstall:
            return _cmd_uninstall(args.uninstall)
    except Exception as exc:
        print(f"Errore: {exc}", file=sys.stderr)
        return 1

    # Modalità GUI
    from .gui import run_gui

    initial = str(Path(args.archive).expanduser()) if args.archive else None
    return run_gui(initial_archive=initial)


if __name__ == "__main__":
    raise SystemExit(main())
