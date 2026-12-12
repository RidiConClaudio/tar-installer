"""Analizzatore sicuro e single-pass per archivi .tar.gz / .tar.*."""

from __future__ import annotations

import os
import platform
import re
import shlex
import struct
import tarfile
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess
from typing import Iterator

from .i18n import get_language, tr
from .models import (
    ArchCompatibility,
    ArchiveAnalysis,
    BundledScript,
    DesktopMetadata,
    ExecutableCandidate,
    IconCandidate,
    PackageKind,
)

SUPPORTED_ARCHIVE_SUFFIXES = (
    ".tar.gz",
    ".tgz",
    ".tar.xz",
    ".txz",
    ".tar.bz2",
    ".tbz2",
    ".tbz",
    ".tar.zst",
    ".tzst",
    ".tar",
)

ELF_MACHINES: dict[int, str] = {
    3: "x86",
    8: "mips",
    20: "ppc",
    21: "ppc64",
    40: "arm",
    62: "x86_64",
    183: "aarch64",
    243: "riscv",
}

ARCH_FRIENDLY_NAMES: dict[str, str] = {
    "x86_64": "x86_64 (Intel/AMD 64-bit)",
    "x86": "x86 (32-bit)",
    "aarch64": "ARM64 (aarch64)",
    "arm": "ARM 32-bit",
    "riscv64": "RISC-V 64-bit",
    "riscv32": "RISC-V 32-bit",
    "ppc64le": "PowerPC 64-bit LE",
    "ppc64": "PowerPC 64-bit",
}

NON_EXEC_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".xpm",
    ".webp",
    ".bmp",
    ".txt",
    ".md",
    ".rst",
    ".pdf",
    ".html",
    ".htm",
    ".css",
    ".xml",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".desktop",
    ".service",
    ".policy",
    ".socket",
    ".timer",
    ".rules",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hpp",
    ".hh",
    ".o",
    ".a",
    ".la",
    ".pc",
    ".cmake",
    ".in",
    ".m4",
    ".am",
    ".ac",
    ".po",
    ".mo",
    ".pot",
    ".qm",
    ".ts",
    ".pak",
    ".dat",
    ".db",
    ".sqlite",
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
    ".wav",
    ".mp3",
    ".ogg",
    ".flac",
    ".mp4",
    ".webm",
    ".zip",
    ".gz",
    ".xz",
    ".bz2",
    ".zst",
    ".jar",
    ".class",
    ".pyc",
    ".pyo",
    ".whl",
    ".man",
    ".1",
    ".2",
    ".3",
    ".5",
    ".7",
    ".8",
    ".license",
    ".copyright",
}

HELPER_SCRIPT_NAMES = {
    "install.sh",
    "install",
    "setup.sh",
    "setup",
    "uninstall.sh",
    "uninstall",
    "remove.sh",
    "configure",
    "config.guess",
    "config.sub",
    "install-sh",
    "depcomp",
    "missing",
    "compile",
    "ltmain.sh",
    "autogen.sh",
    "postinst",
    "prerm",
    "postrm",
    "preinst",
    "chrome-sandbox",
    "nacl_helper",
    "nacl_helper_bootstrap",
    "crashreporter",
    "minidump-analyzer",
    "pingsender",
    "updater",
    "xdg-open",
    "xdg-mime",
    "xdg-settings",
}

INSTALLER_SCRIPT_NAMES = {
    "install.sh",
    "setup.sh",
    "install",
    "installer.sh",
}

SOURCE_INDICATOR_FILES = {
    "makefile",
    "gnumakefile",
    "cmakelists.txt",
    "meson.build",
    "configure",
    "configure.ac",
    "configure.in",
    "cargo.toml",
    "go.mod",
    "pyproject.toml",
    "setup.py",
    "package.json",
    "build.gradle",
    "pom.xml",
    "sconstruct",
    "rakefile",
}

KNOWN_CATEGORIES = [
    "Utility",
    "Network",
    "Graphics",
    "AudioVideo",
    "Development",
    "Game",
    "Office",
    "System",
    "Education",
    "Science",
]

CATEGORY_ALIASES = {
    "utility": "Utility",
    "accessories": "Utility",
    "network": "Network",
    "internet": "Network",
    "remoteaccess": "Network",
    "graphics": "Graphics",
    "audiovideo": "AudioVideo",
    "audio": "AudioVideo",
    "video": "AudioVideo",
    "multimedia": "AudioVideo",
    "development": "Development",
    "ide": "Development",
    "game": "Game",
    "games": "Game",
    "office": "Office",
    "system": "System",
    "settings": "System",
    "education": "Education",
    "science": "Science",
}

SO_PATTERN = re.compile(r"\.so(\.\d+)*$", re.IGNORECASE)
ICON_EXTENSIONS = {".svg", ".png", ".xpm", ".ico"}
ICON_SIZE_RE = re.compile(r"(\d{2,4})x(\d{2,4})")
ARCH_SUFFIX_RE = re.compile(
    r"[-_.](linux|gnu|musl|x86_64|amd64|x64|x86|i386|i686|arm64|aarch64|armv7l?|armhf|riscv64|64bit|32bit|portable|bin|static|glibc\d*)+$",
    re.IGNORECASE,
)
VERSION_RE = re.compile(
    r"[-_.]v?(\d+(?:\.\d+)+(?:[-._]?(?:alpha|beta|rc|pre|post|dev|rel)?\d*)?)$",
    re.IGNORECASE,
)


def normalize_arch(arch: str) -> str:
    """Normalizza i nomi di architettura CPU."""
    a = arch.strip().lower()
    if a in ("x86_64", "amd64", "x64"):
        return "x86_64"
    if a in ("aarch64", "arm64"):
        return "aarch64"
    if a in ("i386", "i486", "i586", "i686", "x86", "ia32"):
        return "x86"
    if a.startswith("armv") or a in ("arm", "armhf", "armel"):
        return "arm"
    return a


def get_host_arch() -> str:
    return normalize_arch(platform.machine())


def format_arch_name(arch: str) -> str:
    key = f"arch.{arch}"
    translated = tr(key)
    return arch if translated == key else translated


ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"


def is_zstd_archive(path: Path) -> bool:
    name = path.name.lower()
    if name.endswith((".tar.zst", ".tzst")):
        return True
    try:
        with open(path, "rb") as f:
            return f.read(4) == ZSTD_MAGIC
    except OSError:
        return False


@contextmanager
def open_tar_archive(path: str | Path) -> Iterator[tarfile.TarFile]:
    """Open any tar archive (.gz, .xz, .bz2, .zst, .tar), working on Python 3.10+."""
    archive_path = Path(path)
    native_zst = "zst" in getattr(tarfile.TarFile, "OPEN_METH", {})
    if is_zstd_archive(archive_path) and not native_zst:
        # Fallback 1: python-zstandard if installed
        try:
            import zstandard  # type: ignore

            with open(archive_path, "rb") as fh:
                dctx = zstandard.ZstdDecompressor()
                with dctx.stream_reader(fh) as reader:
                    with tarfile.open(fileobj=reader, mode="r|") as tf:
                        yield tf
                        return
        except ImportError:
            pass

        # Fallback 2: system zstd CLI streaming into tarfile
        zstd_bin = shutil.which("zstd") or shutil.which("unzstd")
        if zstd_bin:
            proc = subprocess.Popen(
                [zstd_bin, "-dc", str(archive_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                assert proc.stdout is not None
                with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
                    yield tf
            finally:
                if proc.stdout:
                    proc.stdout.close()
                proc.wait(timeout=5)
            return

        raise ValueError(
            f"Cannot open zstd archive '{archive_path.name}': install 'zstd' or use Python 3.14+."
        )

    with tarfile.open(archive_path, "r:*") as tf:
        yield tf


def is_supported_archive(path: str | Path) -> bool:
    name = Path(path).name.lower()
    return any(name.endswith(s) for s in SUPPORTED_ARCHIVE_SUFFIXES)


def strip_archive_suffix(filename: str) -> str:
    lower = filename.lower()
    for suffix in SUPPORTED_ARCHIVE_SUFFIXES:
        if lower.endswith(suffix):
            return filename[: -len(suffix)]
    return filename


def slugify(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[^a-z0-9._-]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-.")
    return s or "app"


def normalize_tar_path(raw: str) -> tuple[str | None, bool]:
    """Normalizza il path di un membro tar. Ritorna (path_pulito, is_unsafe)."""
    p = raw.replace("\\", "/")
    if p.startswith("/"):
        return None, True
    while p.startswith("./"):
        p = p[2:]
    p = p.rstrip("/")
    if not p or p == ".":
        return "", False
    parts = p.split("/")
    if any(part == ".." for part in parts):
        return None, True
    cleaned = "/".join(part for part in parts if part and part != ".")
    return cleaned, False


def parse_elf_header(header: bytes) -> tuple[str, int, int] | None:
    """Analizza l'header ELF (primi >= 20 byte). Ritorna (arch, bits, e_type) o None."""
    if len(header) < 20 or header[:4] != b"\x7fELF":
        return None
    ei_class = header[4]
    ei_data = header[5]
    if ei_class not in (1, 2) or ei_data not in (1, 2):
        return None
    bits = 32 if ei_class == 1 else 64
    endian = "<" if ei_data == 1 else ">"
    e_type, e_machine = struct.unpack(endian + "HH", header[16:20])
    arch = ELF_MACHINES.get(e_machine)
    if arch == "riscv":
        arch = "riscv64" if bits == 64 else "riscv32"
    elif arch == "ppc64" and ei_data == 1:
        arch = "ppc64le"
    elif arch is None:
        arch = f"elf-machine-{e_machine}"
    return arch, bits, e_type


def is_appimage_header(header: bytes, filename: str) -> bool:
    if filename.lower().endswith(".appimage"):
        return True
    if len(header) >= 11 and header[:4] == b"\x7fELF" and header[8:10] == b"AI" and header[10] in (1, 2):
        return True
    return False


def parse_shebang(header: bytes) -> str | None:
    if not header.startswith(b"#!"):
        return None
    first_line = header.split(b"\n", 1)[0]
    try:
        text = first_line[2:].decode("utf-8", errors="replace").strip()
    except Exception:
        return None
    return text or None


def parse_png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    return None


def parse_desktop_file(content: str, archive_path: str) -> DesktopMetadata:
    """Estrae i campi chiave dalla sezione [Desktop Entry] di un file .desktop."""
    meta = DesktopMetadata(archive_path=archive_path)
    in_entry = False
    lang = get_language()
    loc_name_key = f"Name[{lang}]"
    loc_comment_key = f"Comment[{lang}]"
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if key == "Name" and not meta.name:
            meta.name = val
        elif key == loc_name_key:
            meta.name = val
        elif key == "Comment" and not meta.comment:
            meta.comment = val
        elif key == loc_comment_key:
            meta.comment = val
        elif key == "Categories":
            meta.categories = [c.strip() for c in val.split(";") if c.strip()]
        elif key == "Icon":
            meta.icon = val
        elif key == "Exec":
            meta.exec_raw = val
            meta.exec_basename, meta.exec_args = _parse_desktop_exec(val)
        elif key == "Terminal":
            meta.terminal = val.lower() == "true"
        elif key == "StartupWMClass":
            meta.startup_wm_class = val
        elif key == "MimeType":
            meta.mime_type = val
    return meta


def _parse_desktop_exec(exec_value: str) -> tuple[str | None, str]:
    try:
        tokens = shlex.split(exec_value)
    except ValueError:
        tokens = exec_value.split()
    if not tokens:
        return None, ""
    idx = 0
    if tokens[0] == "env":
        idx = 1
        while idx < len(tokens) and "=" in tokens[idx]:
            idx += 1
    if idx >= len(tokens):
        return None, ""
    cmd = os.path.basename(tokens[idx])
    args = " ".join(tokens[idx + 1 :])
    return cmd, args


def infer_name_and_version(source_label: str) -> tuple[str, str | None]:
    """Ricava nome pulito e versione da un nome archivio o cartella root."""
    stem = strip_archive_suffix(source_label)
    # Rimuovi ripetutamente suffissi di architettura/piattaforma in fondo
    prev = None
    cleaned = stem
    while cleaned != prev:
        prev = cleaned
        cleaned = ARCH_SUFFIX_RE.sub("", cleaned)

    version: str | None = None
    m = VERSION_RE.search(cleaned)
    if m:
        version = m.group(1)
        cleaned = cleaned[: m.start()]

    # Secondo passaggio arch nel caso fosse prima della versione (es. app-linux-1.2.3)
    prev = None
    while cleaned != prev:
        prev = cleaned
        cleaned = ARCH_SUFFIX_RE.sub("", cleaned)

    cleaned = cleaned.strip("-_. ")
    if not cleaned:
        cleaned = stem

    # Formatta in modo leggibile preservando maiuscole se già presenti
    if cleaned.islower() or cleaned.isupper():
        display_name = " ".join(part.capitalize() for part in re.split(r"[-_]+", cleaned) if part)
    else:
        display_name = re.sub(r"[-_]+", " ", cleaned).strip()
    return display_name or tr("default.app_name"), version


def pick_category(desktop_meta: DesktopMetadata | None) -> str:
    if desktop_meta and desktop_meta.categories:
        for cat in desktop_meta.categories:
            mapped = CATEGORY_ALIASES.get(cat.lower())
            if mapped:
                return mapped
            if cat in KNOWN_CATEGORIES:
                return cat
    return "Utility"


def evaluate_arch_compatibility(
    host_arch: str,
    detected_arches: list[str],
    has_scripts: bool,
    is_source: bool,
) -> tuple[ArchCompatibility, str]:
    """Determina la compatibilità tra architettura host e binari trovati."""
    unique_arches = sorted(set(detected_arches))
    if not unique_arches:
        if is_source:
            return ArchCompatibility.ARCH_INDEPENDENT, tr("arch.source")
        if has_scripts:
            return (
                ArchCompatibility.ARCH_INDEPENDENT,
                tr("arch.script", host_arch=host_arch),
            )
        return ArchCompatibility.UNKNOWN, tr("arch.unknown")

    if host_arch in unique_arches:
        return (
            ArchCompatibility.COMPATIBLE,
            tr("arch.compatible", host_arch_name=format_arch_name(host_arch)),
        )

    if host_arch == "x86_64" and "x86" in unique_arches:
        return ArchCompatibility.COMPATIBLE_32BIT, tr("arch.compatible_32bit")

    arches_str = ", ".join(format_arch_name(a) for a in unique_arches)
    return (
        ArchCompatibility.INCOMPATIBLE,
        tr(
            "arch.incompatible",
            arches=arches_str,
            host_arch_name=format_arch_name(host_arch),
            host_arch=host_arch,
        ),
    )


def _should_probe_header(rel_path: str, mode: int, size: int) -> bool:
    if size <= 0:
        return False
    basename = os.path.basename(rel_path)
    lower = basename.lower()
    ext = Path(lower).suffix
    if ext in NON_EXEC_EXTENSIONS:
        return False
    if SO_PATTERN.search(lower):
        # Controlliamo solo librerie .so di dimensioni ragionevoli se ci serve rilevare l'arch
        return True
    if mode & 0o111:
        return True
    if ext in (".appimage", ".sh", ".py", ".run", ".bin", ""):
        depth = rel_path.count("/")
        parts = rel_path.split("/")
        if depth <= 2 or "bin" in parts:
            return True
    return False


def analyze_archive(archive_path: str | Path, host_arch: str | None = None) -> ArchiveAnalysis:
    """Analizza un archivio tar.* in un singolo passaggio streaming sicuro."""
    path = Path(archive_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(tr("err.archive_not_found", path=path))

    resolved_host_arch = normalize_arch(host_arch) if host_arch else get_host_arch()
    archive_size = path.stat().st_size

    warnings: list[str] = []
    raw_entries: list[tuple[str, bool, int, int]] = []  # (cleaned_path, is_dir, size, mode)
    # Archivi temporanei raccolti in un solo pass
    desktop_contents: list[tuple[str, str]] = []
    icon_raw: list[tuple[str, str, bytes]] = []  # (cleaned_path, ext, data)
    script_raw: list[tuple[str, str]] = []  # (cleaned_path, content)
    readme_candidates: list[tuple[str, str]] = []
    probed_headers: dict[str, tuple[bytes, int, int]] = {}  # cleaned_path -> (header, size, mode)

    total_files = 0
    total_dirs = 0
    uncompressed_size = 0
    unsafe_count = 0

    try:
        with open_tar_archive(path) as tf:
            while True:
                member = tf.next()
                if member is None:
                    break
                cleaned, is_unsafe = normalize_tar_path(member.name)
                if is_unsafe or cleaned is None:
                    unsafe_count += 1
                    continue
                if not cleaned:
                    continue

                if member.isdir():
                    total_dirs += 1
                    raw_entries.append((cleaned, True, 0, member.mode))
                    continue

                if member.isdev() or member.isfifo():
                    warnings.append(tr("warn.special_file", path=cleaned))
                    continue

                if not (member.isfile() or member.issym() or member.islnk()):
                    continue

                total_files += 1
                uncompressed_size += member.size
                raw_entries.append((cleaned, False, member.size, member.mode))

                if not member.isfile():
                    continue

                basename = os.path.basename(cleaned)
                lower_base = basename.lower()
                ext = Path(lower_base).suffix
                depth = cleaned.count("/")

                # Decidi se leggere contenuto / header in questo singolo passaggio
                need_full_text = False
                need_icon = False
                need_header = False

                if lower_base.endswith(".desktop") and member.size <= 128 * 1024:
                    need_full_text = True
                elif (
                    lower_base in INSTALLER_SCRIPT_NAMES
                    or (lower_base.startswith("install") and lower_base.endswith(".sh"))
                ) and depth <= 2 and member.size <= 256 * 1024:
                    need_full_text = True
                elif (
                    lower_base in ("readme", "readme.md", "readme.txt", "readme.rst")
                    and depth <= 2
                    and member.size <= 256 * 1024
                ):
                    need_full_text = True

                if ext in ICON_EXTENSIONS and member.size <= 2 * 1024 * 1024 and len(icon_raw) < 40:
                    need_icon = True

                if _should_probe_header(cleaned, member.mode, member.size):
                    need_header = True

                if not (need_full_text or need_icon or need_header):
                    continue

                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                try:
                    if need_full_text or need_icon:
                        data = extracted.read()
                        if need_header:
                            probed_headers[cleaned] = (data[:128], member.size, member.mode)
                        if need_icon:
                            icon_raw.append((cleaned, ext, data))
                        if need_full_text:
                            text = data.decode("utf-8", errors="replace")
                            if lower_base.endswith(".desktop"):
                                desktop_contents.append((cleaned, text))
                            elif lower_base.startswith("readme"):
                                readme_candidates.append((cleaned, text))
                            else:
                                script_raw.append((cleaned, text))
                    elif need_header:
                        header = extracted.read(128)
                        probed_headers[cleaned] = (header, member.size, member.mode)
                finally:
                    extracted.close()
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise ValueError(tr("err.archive_unreadable", name=path.name, error=exc)) from exc

    if unsafe_count:
        warnings.append(tr("warn.unsafe_paths", count=unsafe_count))

    # Determina se esiste una singola cartella radice comune
    common_root = _detect_common_root(raw_entries)

    def strip_root(p: str) -> str:
        if common_root and p.startswith(common_root + "/"):
            return p[len(common_root) + 1 :]
        return p

    # Lista file (relativi)
    file_list = [strip_root(p) for p, is_dir, _, _ in raw_entries if not is_dir]

    # Analizza file .desktop (preferendo quello meno profondo)
    desktop_meta: DesktopMetadata | None = None
    if desktop_contents:
        desktop_contents.sort(key=lambda item: (item[0].count("/"), len(item[0])))
        best_desk_path, best_desk_text = desktop_contents[0]
        desktop_meta = parse_desktop_file(best_desk_text, best_desk_path)

    # Inferisci nome app e versione
    name_source = common_root if common_root else path.name
    inferred_name, version = infer_name_and_version(name_source)
    if not version and common_root:
        _, arch_version = infer_name_and_version(path.name)
        version = arch_version

    app_name = desktop_meta.name if (desktop_meta and desktop_meta.name) else inferred_name
    app_slug = slugify(app_name)
    comment = (desktop_meta.comment if (desktop_meta and desktop_meta.comment) else "").strip()
    category = pick_category(desktop_meta)

    # Analizza eseguibili e architetture ELF
    executables: list[ExecutableCandidate] = []
    elf_arches_exec: list[str] = []
    elf_arches_lib: list[str] = []

    for orig_path, (header, size, mode) in probed_headers.items():
        rel_path = strip_root(orig_path)
        if not rel_path:
            continue
        basename = os.path.basename(rel_path)
        lower_base = basename.lower()
        is_shared_lib = bool(SO_PATTERN.search(lower_base))

        elf_info = parse_elf_header(header)
        if elf_info is not None:
            elf_arch, elf_bits, e_type = elf_info
            if is_shared_lib:
                elf_arches_lib.append(elf_arch)
                continue
            if e_type not in (2, 3):  # ET_EXEC o ET_DYN (PIE)
                continue
            elf_arches_exec.append(elf_arch)
            kind = "appimage" if is_appimage_header(header, basename) else "elf"
            is_helper = lower_base in HELPER_SCRIPT_NAMES or rel_path.startswith("init/")
            executables.append(
                ExecutableCandidate(
                    rel_path=rel_path,
                    archive_path=orig_path,
                    kind=kind,
                    arch=elf_arch,
                    elf_bits=elf_bits,
                    size=size,
                    is_helper_or_installer=is_helper,
                )
            )
            continue

        if is_shared_lib:
            continue

        shebang = parse_shebang(header)
        if shebang is not None:
            is_helper = (
                lower_base in HELPER_SCRIPT_NAMES
                or lower_base in INSTALLER_SCRIPT_NAMES
                or rel_path.startswith("init/")
                or (lower_base.startswith("install") and lower_base.endswith(".sh"))
            )
            executables.append(
                ExecutableCandidate(
                    rel_path=rel_path,
                    archive_path=orig_path,
                    kind="script",
                    arch=None,
                    size=size,
                    is_helper_or_installer=is_helper,
                    shebang=shebang,
                )
            )

    # Calcola punteggio degli eseguibili
    _score_executables(executables, app_slug, desktop_meta)
    executables.sort(key=lambda c: (-c.score, c.rel_path.count("/"), len(c.rel_path)))

    # Rileva indicatori di codice sorgente (solo nei primi livelli)
    source_indicators: list[str] = []
    for rel in file_list:
        if rel.count("/") <= 1 and os.path.basename(rel).lower() in SOURCE_INDICATOR_FILES:
            source_indicators.append(rel)

    # Analizza script install.sh rilevati
    install_scripts: list[BundledScript] = []
    for orig_path, text in script_raw:
        rel_path = strip_root(orig_path)
        lower_text = text.lower()
        install_scripts.append(
            BundledScript(
                rel_path=rel_path,
                archive_path=orig_path,
                content=text,
                uses_sudo=("sudo " in lower_text or "pkexec " in lower_text or "/usr/bin" in lower_text),
                has_install_flag=("--install" in lower_text),
                has_remove_flag=("--remove" in lower_text or "--uninstall" in lower_text),
            )
        )
    install_scripts.sort(key=lambda s: (s.rel_path.count("/"), s.rel_path))

    # README migliore
    readme_text: str | None = None
    readme_path: str | None = None
    if readme_candidates:
        readme_candidates.sort(key=lambda item: (item[0].count("/"), len(item[0])))
        readme_path = strip_root(readme_candidates[0][0])
        readme_text = readme_candidates[0][1]

    # Seleziona l'icona migliore
    best_icon = _select_best_icon(icon_raw, strip_root, app_slug, desktop_meta)

    # Classifica tipo di pacchetto
    non_helper_execs = [e for e in executables if not e.is_helper_or_installer]
    elf_execs = [e for e in non_helper_execs if e.kind in ("elf", "appimage")]
    script_execs = [e for e in non_helper_execs if e.kind == "script"]

    if elf_execs:
        package_kind = PackageKind.BINARY_APP
    elif script_execs and not source_indicators:
        package_kind = PackageKind.SCRIPT_APP
    elif source_indicators and not elf_execs:
        package_kind = PackageKind.SOURCE_CODE
    elif script_execs:
        package_kind = PackageKind.SCRIPT_APP
    else:
        package_kind = PackageKind.ARCHIVE_OTHER

    # Eseguibile consigliato
    recommended_executable: str | None = None
    if non_helper_execs:
        recommended_executable = non_helper_execs[0].rel_path
    elif executables:
        recommended_executable = executables[0].rel_path

    # Compatibilità architettura
    detected_arches = sorted(set(elf_arches_exec or elf_arches_lib))
    arch_compat, arch_msg = evaluate_arch_compatibility(
        host_arch=resolved_host_arch,
        detected_arches=detected_arches,
        has_scripts=bool(script_execs),
        is_source=(package_kind == PackageKind.SOURCE_CODE),
    )

    if arch_compat == ArchCompatibility.INCOMPATIBLE:
        warnings.insert(0, arch_msg)

    if package_kind == PackageKind.SOURCE_CODE:
        warnings.append(tr("warn.source_code", files=", ".join(source_indicators[:5])))
    elif not executables:
        warnings.append(tr("warn.no_exec"))

    return ArchiveAnalysis(
        archive_path=str(path),
        archive_name=path.name,
        archive_size=archive_size,
        total_files=total_files,
        total_dirs=total_dirs,
        uncompressed_size=uncompressed_size,
        common_root=common_root,
        app_name=app_name,
        app_slug=app_slug,
        version=version,
        comment=comment,
        category=category,
        package_kind=package_kind,
        host_arch=resolved_host_arch,
        detected_arches=detected_arches,
        arch_compatibility=arch_compat,
        arch_message=arch_msg,
        executables=executables,
        recommended_executable=recommended_executable,
        exec_args=(desktop_meta.exec_args if desktop_meta else ""),
        terminal_app=(desktop_meta.terminal if desktop_meta else False),
        startup_wm_class=(desktop_meta.startup_wm_class if desktop_meta else None),
        desktop_meta=desktop_meta,
        best_icon=best_icon,
        install_scripts=install_scripts,
        readme_text=readme_text,
        readme_path=readme_path,
        source_indicators=source_indicators,
        file_list=file_list,
        warnings=warnings,
    )


def _detect_common_root(entries: list[tuple[str, bool, int, int]]) -> str | None:
    if not entries:
        return None
    top_levels: set[str] = set()
    has_top_level_file = False
    for path, is_dir, _, _ in entries:
        parts = path.split("/")
        top_levels.add(parts[0])
        if len(parts) == 1 and not is_dir:
            has_top_level_file = True
        if len(top_levels) > 1 or has_top_level_file:
            return None
    if len(top_levels) == 1:
        root = next(iter(top_levels))
        # Verifica che ci sia almeno un elemento dentro root/
        if any(p.startswith(root + "/") for p, _, _, _ in entries):
            return root
    return None


def _score_executables(
    executables: list[ExecutableCandidate],
    app_slug: str,
    desktop_meta: DesktopMetadata | None,
) -> None:
    desktop_exec = desktop_meta.exec_basename.lower() if (desktop_meta and desktop_meta.exec_basename) else None
    slug_compact = re.sub(r"[^a-z0-9]", "", app_slug.lower())

    for cand in executables:
        score = 0
        rel = cand.rel_path
        base = os.path.basename(rel)
        base_lower = base.lower()
        stem_lower = Path(base_lower).stem
        stem_compact = re.sub(r"[^a-z0-9]", "", stem_lower)
        depth = rel.count("/")
        parts = rel.lower().split("/")

        if cand.kind == "appimage":
            score += 70
        elif cand.kind == "elf":
            score += 60
        elif cand.kind == "script":
            score += 35

        if desktop_exec and (base_lower == desktop_exec or stem_lower == desktop_exec):
            score += 120

        if stem_compact and slug_compact:
            if stem_compact == slug_compact:
                score += 65
            elif slug_compact in stem_compact or stem_compact in slug_compact:
                score += 25

        if depth == 0:
            score += 30
        elif depth == 1 and parts[0] in ("bin", "app", "opt"):
            score += 25
        elif "bin" in parts:
            score += 15
        else:
            score -= depth * 8

        # Penalità per helper/installer/init
        if cand.is_helper_or_installer:
            score -= 110
        if "test" in parts or "tests" in parts or "examples" in parts:
            score -= 50
        if "libexec" in parts or "helpers" in parts or "resources" in parts:
            score -= 30
        if cand.size > 100_000 and cand.kind == "elf":
            score += 10

        cand.score = score


def _select_best_icon(
    icon_raw: list[tuple[str, str, bytes]],
    strip_root,
    app_slug: str,
    desktop_meta: DesktopMetadata | None,
) -> IconCandidate | None:
    if not icon_raw:
        return None

    desktop_icon = (
        os.path.basename(desktop_meta.icon).lower()
        if (desktop_meta and desktop_meta.icon)
        else None
    )
    if desktop_icon:
        desktop_icon = Path(desktop_icon).stem
    slug_compact = re.sub(r"[^a-z0-9]", "", app_slug.lower())

    candidates: list[IconCandidate] = []
    for orig_path, ext, data in icon_raw:
        rel_path = strip_root(orig_path)
        lower_path = rel_path.lower()
        stem = Path(os.path.basename(lower_path)).stem
        stem_compact = re.sub(r"[^a-z0-9]", "", stem)

        score = 0
        size_hint = 64

        if ext == ".svg":
            score += 110
            size_hint = 512
        elif ext == ".png":
            dims = parse_png_dimensions(data)
            if dims:
                w, h = dims
                size_hint = max(w, h)
                # Preferisci icone quadrate
                if w == h:
                    score += 15
            else:
                m = ICON_SIZE_RE.search(lower_path)
                if m:
                    size_hint = int(m.group(1))
            if 128 <= size_hint <= 512:
                score += 85
            elif 64 <= size_hint < 128:
                score += 65
            elif 48 <= size_hint < 64:
                score += 50
            elif 32 <= size_hint < 48:
                score += 30
            elif size_hint > 512:
                score += 60
            else:
                score += 10
        elif ext in (".ico", ".xpm"):
            score += 25
            size_hint = 48

        if desktop_icon and (stem == desktop_icon or desktop_icon in stem):
            score += 70
        if slug_compact and stem_compact:
            if stem_compact == slug_compact:
                score += 55
            elif slug_compact in stem_compact:
                score += 30

        if "icons" in lower_path or "pixmaps" in lower_path:
            score += 20
        if "apps" in lower_path:
            score += 15
        if any(bad in lower_path for bad in ("symbolic", "tray", "status", "badge", "screenshot", "banner", "splash")):
            score -= 40

        candidates.append(
            IconCandidate(
                archive_path=orig_path,
                rel_path=rel_path,
                ext=ext,
                size_hint=size_hint,
                score=score,
                data=data,
            )
        )

    candidates.sort(key=lambda c: (-c.score, -c.size_hint, len(c.rel_path)))
    return candidates[0]
