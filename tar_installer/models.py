"""Modelli dati per TarInstaller."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ArchCompatibility(str, Enum):
    COMPATIBLE = "compatible"
    COMPATIBLE_32BIT = "compatible_32bit"
    INCOMPATIBLE = "incompatible"
    ARCH_INDEPENDENT = "arch_independent"
    UNKNOWN = "unknown"


class PackageKind(str, Enum):
    BINARY_APP = "binary_app"
    SCRIPT_APP = "script_app"
    SOURCE_CODE = "source_code"
    ARCHIVE_OTHER = "archive_other"


@dataclass
class ExecutableCandidate:
    """Rappresenta un eseguibile o script rilevato dentro l'archivio."""

    rel_path: str  # Percorso relativo (già privato dell'eventuale root comune)
    archive_path: str  # Percorso originale nell'archivio tar
    kind: str  # "elf", "appimage", "script", "other"
    arch: str | None = None  # es. "x86_64", "aarch64", "x86", None
    elf_bits: int | None = None  # 32 o 64
    score: int = 0
    size: int = 0
    is_helper_or_installer: bool = False
    shebang: str | None = None

    @property
    def display_label(self) -> str:
        parts = [self.rel_path]
        tags: list[str] = []
        if self.kind == "appimage":
            tags.append("AppImage")
        elif self.kind == "elf":
            tags.append(self.arch or "ELF")
        elif self.kind == "script":
            tags.append("script")
        if self.is_helper_or_installer:
            tags.append("helper/installer")
        if tags:
            parts.append(f"[{', '.join(tags)}]")
        return " ".join(parts)


@dataclass
class DesktopMetadata:
    """Metadati estratti da un eventuale file .desktop incluso nell'archivio."""

    archive_path: str
    name: str | None = None
    comment: str | None = None
    categories: list[str] = field(default_factory=list)
    icon: str | None = None
    exec_raw: str | None = None
    exec_basename: str | None = None
    exec_args: str = ""
    terminal: bool = False
    startup_wm_class: str | None = None
    mime_type: str | None = None


@dataclass
class IconCandidate:
    """Icona estratta in memoria dall'archivio."""

    archive_path: str
    rel_path: str
    ext: str  # ".svg", ".png", ".xpm", ".ico"
    size_hint: int  # es. 256 per 256x256, 512 per svg
    score: int
    data: bytes = field(repr=False)


@dataclass
class BundledScript:
    """Script di installazione (es. install.sh) o README rilevato nell'archivio."""

    rel_path: str
    archive_path: str
    content: str
    uses_sudo: bool = False
    has_install_flag: bool = False
    has_remove_flag: bool = False


@dataclass
class ArchiveAnalysis:
    """Risultato completo dell'analisi di un archivio .tar.*."""

    archive_path: str
    archive_name: str
    archive_size: int
    total_files: int
    total_dirs: int
    uncompressed_size: int
    common_root: str | None  # es. "anydesk-8.1.1" se tutti i file stanno dentro un'unica cartella
    app_name: str
    app_slug: str
    version: str | None
    comment: str
    category: str
    package_kind: PackageKind
    host_arch: str
    detected_arches: list[str] = field(default_factory=list)
    arch_compatibility: ArchCompatibility = ArchCompatibility.UNKNOWN
    arch_message: str = ""
    executables: list[ExecutableCandidate] = field(default_factory=list)
    recommended_executable: str | None = None  # rel_path
    exec_args: str = ""
    terminal_app: bool = False
    startup_wm_class: str | None = None
    desktop_meta: DesktopMetadata | None = None
    best_icon: IconCandidate | None = None
    install_scripts: list[BundledScript] = field(default_factory=list)
    readme_text: str | None = None
    readme_path: str | None = None
    source_indicators: list[str] = field(default_factory=list)
    file_list: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class InstallOptions:
    """Opzioni scelte dall'utente prima dell'installazione."""

    archive_path: str
    app_name: str
    app_id: str
    version: str | None
    comment: str
    executable_rel_path: str
    exec_args: str = ""
    category: str = "Utility"
    terminal: bool = False
    startup_wm_class: str | None = None
    create_menu_entry: bool = True
    create_bin_symlink: bool = True
    bin_command_name: str = ""
    create_desktop_shortcut: bool = False
    overwrite_existing: bool = False
    allow_incompatible_arch: bool = False


@dataclass
class InstalledApp:
    """Record persistito nel registro delle app installate da TarInstaller."""

    app_id: str
    app_name: str
    version: str | None
    comment: str
    category: str
    install_dir: str
    executable_path: str
    executable_rel_path: str
    source_archive: str
    installed_at: str
    arch: str
    installed_size: int
    desktop_file: str | None = None
    desktop_shortcut: str | None = None
    bin_symlink: str | None = None
    icon_paths: list[str] = field(default_factory=list)
    primary_icon: str | None = None
    terminal: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InstalledApp":
        known = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


@dataclass
class InstallResult:
    """Esito di una installazione."""

    installed_app: InstalledApp
    missing_libraries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
