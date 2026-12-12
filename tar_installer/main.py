"""CLI and GUI entry point for TarInstaller."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import APP_NAME, __version__
from .analyzer import analyze_archive, format_arch_name, slugify
from .i18n import SUPPORTED_LANGUAGES, set_language, tr
from .installer import (
    AppRegistry,
    TarInstallerPaths,
    format_bytes,
    install_archive,
    uninstall_app,
)
from .models import ArchCompatibility, InstallOptions


def _pre_parse_lang(argv: list[str] | None) -> None:
    tokens = argv if argv is not None else sys.argv[1:]
    for idx, tok in enumerate(tokens):
        if tok == "--lang" and idx + 1 < len(tokens):
            set_language(tokens[idx + 1])
            return
        if tok.startswith("--lang="):
            set_language(tok.split("=", 1)[1])
            return


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tar-installer",
        description=tr("cli.desc"),
    )
    parser.add_argument("archive", nargs="?", help=tr("cli.help.archive"))
    parser.add_argument("--inspect", metavar="ARCHIVE", help=tr("cli.help.inspect"))
    parser.add_argument("--install", metavar="ARCHIVE", help=tr("cli.help.install"))
    parser.add_argument("--name", help=tr("cli.help.name"))
    parser.add_argument("--exec", dest="exec_rel", help=tr("cli.help.exec"))
    parser.add_argument("--overwrite", action="store_true", help=tr("cli.help.overwrite"))
    parser.add_argument("--force-arch", action="store_true", help=tr("cli.help.force_arch"))
    parser.add_argument("--no-menu", action="store_true", help=tr("cli.help.no_menu"))
    parser.add_argument("--no-bin", action="store_true", help=tr("cli.help.no_bin"))
    parser.add_argument("--list", action="store_true", help=tr("cli.help.list"))
    parser.add_argument("--uninstall", metavar="APP_ID", help=tr("cli.help.uninstall"))
    parser.add_argument(
        "--setup-desktop",
        action="store_true",
        help="Install desktop menu entry and file manager context menus (Dolphin, Nemo, Nautilus, Caja).",
    )
    parser.add_argument(
        "--lang",
        choices=SUPPORTED_LANGUAGES,
        help=tr("cli.help.lang"),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    return parser


def _cmd_inspect(archive_path: str) -> int:
    analysis = analyze_archive(archive_path)
    print(tr("cli.inspect.archive", name=analysis.archive_name, size=format_bytes(analysis.archive_size)))
    ver = f" v{analysis.version}" if analysis.version else ""
    print(tr("cli.inspect.app", name=analysis.app_name, ver=ver))
    print(tr("cli.inspect.kind", kind=analysis.package_kind.value))
    print(tr("cli.inspect.host", host=format_arch_name(analysis.host_arch)))
    arches = ", ".join(analysis.detected_arches) if analysis.detected_arches else tr("cli.inspect.none")
    print(tr("cli.inspect.elf", arches=arches))
    print(tr("cli.inspect.compat", compat=analysis.arch_compatibility.value, msg=analysis.arch_message))
    print(tr("cli.inspect.files", count=analysis.total_files, size=format_bytes(analysis.uncompressed_size)))
    if analysis.recommended_executable:
        print(tr("cli.inspect.exec", exec=analysis.recommended_executable))
    if analysis.executables:
        print(tr("cli.inspect.candidates"))
        for c in analysis.executables[:10]:
            print(f"  - {c.display_label} (score={c.score})")
    if analysis.install_scripts:
        print(tr("cli.inspect.scripts"))
        for sc in analysis.install_scripts:
            print(f"  - {sc.rel_path} (sudo={sc.uses_sudo}, --install={sc.has_install_flag})")
    if analysis.warnings:
        print(tr("cli.inspect.warnings"))
        for w in analysis.warnings:
            print(f"  ! {w}")
    return 0 if analysis.arch_compatibility != ArchCompatibility.INCOMPATIBLE else 2


def _cmd_install(args: argparse.Namespace) -> int:
    analysis = analyze_archive(args.install)
    exec_rel = args.exec_rel or analysis.recommended_executable
    if not exec_rel:
        print(tr("cli.err.no_exec"), file=sys.stderr)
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
    print(tr("cli.installed.ok", name=app.app_name, app_id=app.app_id))
    print(tr("cli.installed.dir", path=app.install_dir))
    print(tr("cli.installed.exec", path=app.executable_path))
    if app.bin_symlink:
        print(tr("cli.installed.bin", path=app.bin_symlink))
    if app.desktop_file:
        print(tr("cli.installed.menu", path=app.desktop_file))
    if res.missing_libraries:
        print(tr("cli.installed.missing_libs"))
        for lib in res.missing_libraries:
            print(f"  - {lib}")
    for w in res.warnings:
        print(tr("cli.installed.warning", msg=w))
    return 0


def _cmd_list() -> int:
    paths = TarInstallerPaths.default()
    apps = AppRegistry(paths.registry_file).load_all()
    if not apps:
        print(tr("cli.list.empty"))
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
    print(tr("cli.uninstalled", name=app.app_name, app_id=app.app_id))
    return 0


def main(argv: list[str] | None = None) -> int:
    _pre_parse_lang(argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.lang:
        set_language(args.lang)

    try:
        if args.inspect:
            return _cmd_inspect(args.inspect)
        if args.install:
            return _cmd_install(args)
        if args.list:
            return _cmd_list()
        if args.uninstall:
            return _cmd_uninstall(args.uninstall)
        if args.setup_desktop:
            from .desktop_integration import install_desktop_integration

            created = install_desktop_integration()
            print("Desktop integration installed:")
            for p in created:
                print(f"  - {p}")
            return 0
    except Exception as exc:
        print(tr("cli.error", error=exc), file=sys.stderr)
        return 1

    from .gui import run_gui

    initial = str(Path(args.archive).expanduser()) if args.archive else None
    return run_gui(initial_archive=initial)


if __name__ == "__main__":
    raise SystemExit(main())
