"""Test automatici per TarInstaller (analyzer, installer, sicurezza, CLI e GUI headless)."""

from __future__ import annotations

import io
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tar_installer.analyzer import analyze_archive, parse_elf_header
from tar_installer.i18n import get_language, set_language
from tar_installer.installer import (
    AppRegistry,
    TarInstallerPaths,
    install_archive,
    safe_extract_archive,
    uninstall_app,
)
from tar_installer.models import ArchCompatibility, InstallOptions, PackageKind


def make_fake_elf(machine: int = 62, bits: int = 64, e_type: int = 3) -> bytes:
    """Costruisce un header ELF minimo valido (64 byte)."""
    ei_class = 2 if bits == 64 else 1
    ei_data = 1  # little-endian
    e_ident = bytes([0x7F, ord("E"), ord("L"), ord("F"), ei_class, ei_data, 1]) + b"\x00" * 9
    rest = struct.pack("<HHI", e_type, machine, 1) + b"\x00" * 40
    return e_ident + rest


def make_tar(path: Path, entries: list[tuple[str, bytes | None, int, str | None]], mode: str = "w:gz") -> Path:
    """Create a tar archive (supports w:zst on Python < 3.14 via system zstd CLI)."""
    native_zst = "zst" in getattr(tarfile.TarFile, "OPEN_METH", {})
    if mode == "w:zst" and not native_zst:
        raw_tar = path.with_suffix(".tmp.tar")
        make_tar(raw_tar, entries, mode="w:")
        zstd_bin = shutil.which("zstd")
        if not zstd_bin:
            raise RuntimeError("zstd binary required to create .tar.zst on Python < 3.14")
        subprocess.run([zstd_bin, "-q", "-f", str(raw_tar), "-o", str(path)], check=True)
        raw_tar.unlink(missing_ok=True)
        return path

    with tarfile.open(path, mode) as tf:
        for name, content, unix_mode, link_target in entries:
            info = tarfile.TarInfo(name=name)
            info.mode = unix_mode
            if link_target is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = link_target
                tf.addfile(info)
            elif content is None:
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                info.size = len(content)
                tf.addfile(info, io.BytesIO(content))
    return path


class TestTarInstaller(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = TarInstallerPaths(
            base_dir=self.root / "tar-installer",
            applications_dir=self.root / "applications",
            bin_dir=self.root / "bin",
            hicolor_dir=self.root / "icons" / "hicolor",
            desktop_dir=self.root / "Scrivania",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_elf_header_parser(self) -> None:
        self.assertEqual(parse_elf_header(make_fake_elf(62, 64, 3)), ("x86_64", 64, 3))
        self.assertEqual(parse_elf_header(make_fake_elf(183, 64, 3)), ("aarch64", 64, 3))
        self.assertEqual(parse_elf_header(make_fake_elf(3, 32, 2)), ("x86", 32, 2))
        self.assertIsNone(parse_elf_header(b"#!/bin/bash\necho hi\n"))

    def _make_arm64_bundle(self) -> Path:
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>'
        install_sh = (
            b"#!/bin/bash\n"
            b"# Usage: ./install.sh --install | --remove\n"
            b"sudo cp demoapp /usr/bin/demoapp\n"
        )
        desktop_bytes = (
            b"[Desktop Entry]\n"
            b"Name=RemoteDesk\n"
            b"Exec=remotedesk %u\n"
            b"Icon=remotedesk\n"
            b"Categories=Network;\n"
        )
        return make_tar(
            self.root / "remotedesk-8.1.1-arm64.tar.gz",
            [
                ("remotedesk-8.1.1", None, 0o755, None),
                ("remotedesk-8.1.1/remotedesk", make_fake_elf(183, 64, 3), 0o755, None),
                ("remotedesk-8.1.1/install.sh", install_sh, 0o755, None),
                ("remotedesk-8.1.1/remotedesk.desktop", desktop_bytes, 0o644, None),
                ("remotedesk-8.1.1/README", b"RemoteDesk README\n", 0o644, None),
                ("remotedesk-8.1.1/icons/hicolor/scalable/apps/remotedesk.svg", svg_bytes, 0o644, None),
                ("remotedesk-8.1.1/init/remotedesk", b"#!/bin/sh\necho init\n", 0o755, None),
            ],
            mode="w:gz",
        )

    def test_arm64_archive_detected_incompatible(self) -> None:
        arm_tar = self._make_arm64_bundle()

        analysis = analyze_archive(arm_tar, host_arch="x86_64")
        self.assertEqual(analysis.app_name, "RemoteDesk")
        self.assertEqual(analysis.version, "8.1.1")
        self.assertEqual(analysis.common_root, "remotedesk-8.1.1")
        self.assertEqual(analysis.detected_arches, ["aarch64"])
        self.assertEqual(analysis.arch_compatibility, ArchCompatibility.INCOMPATIBLE)
        self.assertEqual(analysis.recommended_executable, "remotedesk")
        self.assertIsNotNone(analysis.best_icon)
        self.assertEqual(analysis.best_icon.ext, ".svg")
        self.assertTrue(any(s.rel_path == "install.sh" and s.uses_sudo and s.has_install_flag for s in analysis.install_scripts))
        self.assertIsNotNone(analysis.readme_text)

        # Installazione bloccata di default se architettura incompatibile
        opts = InstallOptions(
            archive_path=str(arm_tar),
            app_name=analysis.app_name,
            app_id=analysis.app_slug,
            version=analysis.version,
            comment=analysis.comment,
            executable_rel_path="remotedesk",
        )
        with self.assertRaises(RuntimeError):
            install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)

    def test_full_install_update_and_uninstall_lifecycle(self) -> None:
        svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6"/></svg>'
        desktop_bytes = (
            b"[Desktop Entry]\n"
            b"Name=CoolApp\n"
            b"Comment=Una app di prova\n"
            b"Exec=coolapp %u\n"
            b"Icon=coolapp\n"
            b"Categories=Network;Utility;\n"
        )
        archive = make_tar(
            self.root / "coolapp-2.3.1-linux-x86_64.tar.gz",
            [
                ("coolapp-2.3.1", None, 0o755, None),
                ("coolapp-2.3.1/coolapp", make_fake_elf(62, 64, 3), 0o755, None),
                ("coolapp-2.3.1/coolapp.desktop", desktop_bytes, 0o644, None),
                ("coolapp-2.3.1/icons/coolapp.svg", svg_bytes, 0o644, None),
                ("coolapp-2.3.1/coolapp-link", None, 0o777, "coolapp"),
            ],
            mode="w:gz",
        )

        analysis = analyze_archive(archive, host_arch="x86_64")
        self.assertEqual(analysis.app_name, "CoolApp")
        self.assertEqual(analysis.version, "2.3.1")
        self.assertEqual(analysis.category, "Network")
        self.assertEqual(analysis.arch_compatibility, ArchCompatibility.COMPATIBLE)
        self.assertEqual(analysis.recommended_executable, "coolapp")
        self.assertIsNotNone(analysis.best_icon)

        opts = InstallOptions(
            archive_path=str(archive),
            app_name=analysis.app_name,
            app_id=analysis.app_slug,
            version=analysis.version,
            comment=analysis.comment,
            executable_rel_path="coolapp",
            exec_args=analysis.exec_args,
            category=analysis.category,
            create_menu_entry=True,
            create_bin_symlink=True,
            bin_command_name="coolapp",
            create_desktop_shortcut=True,
        )
        res = install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)
        app = res.installed_app

        self.assertTrue(Path(app.install_dir).is_dir())
        self.assertTrue(Path(app.executable_path).is_file())
        self.assertTrue(os.access(app.executable_path, os.X_OK))
        self.assertTrue((Path(app.install_dir) / "coolapp-link").is_symlink())
        self.assertIsNotNone(app.desktop_file)
        self.assertTrue(Path(app.desktop_file).is_file())
        self.assertIn("%u", Path(app.desktop_file).read_text(encoding="utf-8"))
        self.assertIsNotNone(app.desktop_shortcut)
        self.assertTrue(Path(app.desktop_shortcut).is_file())
        self.assertIsNotNone(app.bin_symlink)
        self.assertTrue(Path(app.bin_symlink).is_symlink())
        self.assertTrue(len(app.icon_paths) >= 2)
        for icon_p in app.icon_paths:
            self.assertTrue(Path(icon_p).is_file())

        # Re-installazione senza overwrite deve fallire
        with self.assertRaises(FileExistsError):
            install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)

        # Re-installazione con overwrite riesce
        opts.overwrite_existing = True
        res2 = install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)
        self.assertEqual(res2.installed_app.app_id, "coolapp")

        # Disinstallazione completa
        removed = uninstall_app("coolapp", paths=self.paths, refresh_caches=False)
        self.assertEqual(removed.app_id, "coolapp")
        self.assertFalse(Path(app.install_dir).exists())
        self.assertFalse(Path(app.desktop_file).exists())
        self.assertFalse(Path(app.desktop_shortcut).exists())
        self.assertFalse(Path(app.bin_symlink).exists())
        for icon_p in app.icon_paths:
            self.assertFalse(Path(icon_p).exists())
        self.assertEqual(AppRegistry(self.paths.registry_file).load_all(), [])

    def test_script_app_tar_zst_and_execution(self) -> None:
        script = b"#!/usr/bin/env bash\necho 'HELLO_FROM_TAR_INSTALLER'\n"
        archive = make_tar(
            self.root / "mytool-1.0.tar.zst",
            [
                ("mytool-1.0/bin/mytool", script, 0o755, None),
            ],
            mode="w:zst",
        )
        analysis = analyze_archive(archive, host_arch="x86_64")
        self.assertEqual(analysis.package_kind, PackageKind.SCRIPT_APP)
        self.assertEqual(analysis.arch_compatibility, ArchCompatibility.ARCH_INDEPENDENT)
        self.assertEqual(analysis.recommended_executable, "bin/mytool")

        opts = InstallOptions(
            archive_path=str(archive),
            app_name="MyTool",
            app_id="mytool",
            version="1.0",
            comment="",
            executable_rel_path="bin/mytool",
            create_bin_symlink=True,
            bin_command_name="mytool",
        )
        res = install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)
        out = subprocess.check_output([res.installed_app.bin_symlink], text=True).strip()
        self.assertEqual(out, "HELLO_FROM_TAR_INSTALLER")

    def test_source_code_archive_detection(self) -> None:
        archive = make_tar(
            self.root / "mylib-0.9.tar.xz",
            [
                ("mylib-0.9/CMakeLists.txt", b"cmake_minimum_required(VERSION 3.20)\n", 0o644, None),
                ("mylib-0.9/src/main.c", b"int main() { return 0; }\n", 0o644, None),
                ("mylib-0.9/README.md", b"# MyLib\nBuild with cmake.\n", 0o644, None),
            ],
            mode="w:xz",
        )
        analysis = analyze_archive(archive, host_arch="x86_64")
        self.assertEqual(analysis.package_kind, PackageKind.SOURCE_CODE)
        self.assertIn("CMakeLists.txt", analysis.source_indicators)
        self.assertIsNotNone(analysis.readme_text)

    def test_path_traversal_and_symlink_escape_blocked(self) -> None:
        archive = make_tar(
            self.root / "evil.tar.gz",
            [
                ("ok.txt", b"safe", 0o644, None),
                ("../escape.txt", b"pwn", 0o644, None),
                ("/tmp/abs_escape.txt", b"pwn", 0o644, None),
                ("badlink", None, 0o777, "../../etc/passwd"),
                ("abslink", None, 0o777, "/etc/passwd"),
            ],
            mode="w:gz",
        )
        dest = self.root / "extract_dest"
        warnings = safe_extract_archive(archive, dest)
        self.assertTrue((dest / "ok.txt").is_file())
        self.assertFalse((self.root / "escape.txt").exists())
        self.assertFalse(Path("/tmp/abs_escape.txt").exists())
        self.assertFalse((dest / "badlink").exists())
        self.assertFalse((dest / "abslink").exists())
        self.assertGreaterEqual(len(warnings), 4)

    def test_does_not_overwrite_unrelated_bin_command(self) -> None:
        self.paths.bin_dir.mkdir(parents=True, exist_ok=True)
        existing_cmd = self.paths.bin_dir / "mycmd"
        existing_cmd.write_text("#!/bin/sh\necho original\n", encoding="utf-8")

        archive = make_tar(
            self.root / "mycmd-1.0.tar.gz",
            [("mycmd", b"#!/bin/sh\necho new\n", 0o755, None)],
        )
        analysis = analyze_archive(archive, host_arch="x86_64")
        opts = InstallOptions(
            archive_path=str(archive),
            app_name="MyCmd",
            app_id="mycmd",
            version="1.0",
            comment="",
            executable_rel_path="mycmd",
            create_bin_symlink=True,
            bin_command_name="mycmd",
        )
        res = install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)
        self.assertIsNone(res.installed_app.bin_symlink)
        self.assertIn("original", existing_cmd.read_text(encoding="utf-8"))
        self.assertTrue(len(res.warnings) >= 1)

    def test_zstd_cli_fallback_on_older_python(self) -> None:
        if not shutil.which("zstd"):
            self.skipTest("zstd CLI not installed")
        script = b"#!/usr/bin/env bash\necho 'ZSTD_FALLBACK_OK'\n"
        archive = make_tar(
            self.root / "ztool-1.0.tar.zst",
            [("ztool-1.0/ztool", script, 0o755, None)],
            mode="w:zst",
        )
        # Simulate Python < 3.14 where 'zst' is absent from tarfile.TarFile.OPEN_METH
        fake_meth = {k: v for k, v in tarfile.TarFile.OPEN_METH.items() if k != "zst"}
        with mock.patch.object(tarfile.TarFile, "OPEN_METH", fake_meth):
            analysis = analyze_archive(archive, host_arch="x86_64")
            self.assertEqual(analysis.recommended_executable, "ztool")
            opts = InstallOptions(
                archive_path=str(archive),
                app_name="ZTool",
                app_id="ztool",
                version="1.0",
                comment="",
                executable_rel_path="ztool",
                create_bin_symlink=True,
                bin_command_name="ztool",
            )
            res = install_archive(opts, analysis=analysis, paths=self.paths, refresh_caches=False)
            out = subprocess.check_output([res.installed_app.bin_symlink], text=True).strip()
            self.assertEqual(out, "ZSTD_FALLBACK_OK")

    def test_i18n_en_and_it(self) -> None:
        arm_tar = self._make_arm64_bundle()
        prev = get_language()
        try:
            set_language("en")
            a_en = analyze_archive(arm_tar, host_arch="x86_64")
            self.assertIn("INCOMPATIBLE ARCHITECTURE", a_en.arch_message)
            set_language("it")
            a_it = analyze_archive(arm_tar, host_arch="x86_64")
            self.assertIn("ARCHITETTURA INCOMPATIBILE", a_it.arch_message)
        finally:
            set_language(prev)

    def test_gui_headless_smoke(self) -> None:
        """Verify PyQt6 GUI starts, loads ARM64 archive, and switches EN/IT cleanly."""
        arm_tar = self._make_arm64_bundle()
        code = (
            "import os, sys\n"
            "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
            "os.environ['TAR_INSTALLER_LANG'] = 'en'\n"
            f"sys.path.insert(0, {str(PROJECT_ROOT)!r})\n"
            "from PyQt6.QtWidgets import QApplication\n"
            "from PyQt6.QtCore import QTimer\n"
            "from tar_installer.gui import TarInstallerWindow\n"
            "app = QApplication([])\n"
            f"win = TarInstallerWindow(initial_archive={str(arm_tar)!r})\n"
            "win.show()\n"
            "def check():\n"
            "    if win._analyze_worker and win._analyze_worker.isRunning():\n"
            "        QTimer.singleShot(100, check)\n"
            "        return\n"
            "    assert win.current_analysis is not None\n"
            "    assert win.arch_banner.isVisible()\n"
            "    assert 'INCOMPATIBLE ARCHITECTURE' in win.arch_banner_label.text()\n"
            "    assert win.btn_run_install_sh.isVisible()\n"
            "    assert win.combo_exec.currentData() == 'remotedesk'\n"
            "    win.lang_combo.setCurrentIndex(1)  # switch to IT live\n"
            "    assert 'ARCHITETTURA INCOMPATIBILE' in win.arch_banner_label.text()\n"
            "    win.lang_combo.setCurrentIndex(0)  # switch back to EN live\n"
            "    assert 'INCOMPATIBLE ARCHITECTURE' in win.arch_banner_label.text()\n"
            "    win.close()\n"
            "    app.quit()\n"
            "QTimer.singleShot(150, check)\n"
            "QTimer.singleShot(8000, lambda: (sys.stderr.write('TIMEOUT\\n'), app.exit(1)))\n"
            "sys.exit(app.exec())\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, f"GUI smoke test fallito:\nSTDOUT={proc.stdout}\nSTDERR={proc.stderr}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
