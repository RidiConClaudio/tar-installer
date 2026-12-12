"""Interfaccia grafica nativa PyQt6 (KDE Plasma friendly) per TarInstaller."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__
from .analyzer import (
    SUPPORTED_ARCHIVE_SUFFIXES,
    analyze_archive,
    format_arch_name,
    get_host_arch,
    is_supported_archive,
    slugify,
)
from .installer import (
    AppRegistry,
    TarInstallerPaths,
    format_bytes,
    install_archive,
    launch_install_script_in_terminal,
    launch_installed_app,
    open_in_file_manager,
    resolve_downloads_dir,
    stage_archive,
    uninstall_app,
)
from .models import (
    ArchCompatibility,
    ArchiveAnalysis,
    IconCandidate,
    InstalledApp,
    InstallOptions,
    InstallResult,
    PackageKind,
)

CATEGORY_ITEMS: list[tuple[str, str]] = [
    ("Utility", "Accessori / Utility"),
    ("Network", "Internet e Rete"),
    ("Graphics", "Grafica"),
    ("AudioVideo", "Audio e Video"),
    ("Development", "Sviluppo"),
    ("Game", "Giochi"),
    ("Office", "Ufficio"),
    ("System", "Sistema"),
    ("Education", "Istruzione"),
    ("Science", "Scienza"),
]

ARCHIVE_FILE_FILTER = (
    "Archivi Tar (*.tar.gz *.tgz *.tar.xz *.txz *.tar.bz2 *.tbz2 *.tbz *.tar.zst *.tzst *.tar);;"
    "Tutti i file (*)"
)


def pixmap_from_icon_bytes(data: bytes, ext: str, size: int = 56) -> QPixmap:
    """Renderizza un'icona SVG o raster in un QPixmap nitido."""
    if ext.lower() == ".svg":
        renderer = QSvgRenderer(QByteArray(data))
        if renderer.isValid():
            pm = QPixmap(size, size)
            pm.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            renderer.render(painter)
            painter.end()
            return pm
    pm = QPixmap()
    if pm.loadFromData(data):
        return pm.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return QPixmap()


def pixmap_from_file(path_str: str | None, size: int = 36) -> QPixmap:
    if not path_str:
        return QPixmap()
    p = Path(path_str)
    if not p.is_file():
        return QPixmap()
    try:
        return pixmap_from_icon_bytes(p.read_bytes(), p.suffix, size=size)
    except OSError:
        return QPixmap()


def load_app_icon() -> QIcon:
    candidates = [
        Path(__file__).resolve().parent.parent / "assets" / "tar-installer.svg",
        Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "tar-installer.svg",
    ]
    for p in candidates:
        if p.is_file():
            return QIcon(str(p))
    return QIcon.fromTheme("package-x-generic")


class AnalyzeWorker(QThread):
    finished_ok = pyqtSignal(object)  # ArchiveAnalysis
    failed = pyqtSignal(str)

    def __init__(self, archive_path: str):
        super().__init__()
        self.archive_path = archive_path

    def run(self) -> None:
        try:
            analysis = analyze_archive(self.archive_path)
            self.finished_ok.emit(analysis)
        except Exception as exc:
            self.failed.emit(str(exc))


class InstallWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(object)  # InstallResult
    failed = pyqtSignal(str)

    def __init__(
        self,
        options: InstallOptions,
        analysis: ArchiveAnalysis,
        paths: TarInstallerPaths,
    ):
        super().__init__()
        self.options = options
        self.analysis = analysis
        self.paths = paths

    def run(self) -> None:
        try:
            result = install_archive(
                options=self.options,
                analysis=self.analysis,
                paths=self.paths,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                refresh_caches=True,
            )
            self.finished_ok.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class FilePickerDialog(QDialog):
    """Dialog per selezionare qualsiasi file interno all'archivio come eseguibile."""

    def __init__(self, files: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Scegli file eseguibile nell'archivio")
        self.resize(560, 420)
        self._all_files = files
        self.selected_file: str | None = None

        layout = QVBoxLayout(self)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filtra file nell'archivio...")
        self.search_edit.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._accept_selected)
        layout.addWidget(self.list_widget)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_selected)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._apply_filter("")

    def _apply_filter(self, text: str) -> None:
        q = text.strip().lower()
        self.list_widget.clear()
        for f in self._all_files:
            if not q or q in f.lower():
                self.list_widget.addItem(f)
        if self.list_widget.count() > 0:
            self.list_widget.setCurrentRow(0)

    def _accept_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is not None:
            self.selected_file = item.text()
            self.accept()


class DropFrame(QFrame):
    """Area drag-and-drop per trascinare un archivio .tar.gz."""

    file_dropped = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("dropFrame")
        self._set_drag_active(False)

    def _set_drag_active(self, active: bool) -> None:
        if active:
            self.setStyleSheet(
                "#dropFrame { border: 2px dashed palette(highlight); border-radius: 10px; "
                "background: rgba(37, 99, 235, 0.12); }"
            )
        else:
            self.setStyleSheet(
                "#dropFrame { border: 1px dashed palette(mid); border-radius: 10px; "
                "background: palette(alternate-base); }"
            )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and is_supported_archive(url.toLocalFile()):
                    self._set_drag_active(True)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, _event) -> None:
        self._set_drag_active(False)

    def dropEvent(self, event: QDropEvent) -> None:
        self._set_drag_active(False)
        for url in event.mimeData().urls():
            if url.isLocalFile():
                local_path = url.toLocalFile()
                if is_supported_archive(local_path):
                    self.file_dropped.emit(local_path)
                    event.acceptProposedAction()
                    return
        event.ignore()


class TarInstallerWindow(QMainWindow):
    def __init__(self, initial_archive: str | None = None, paths: TarInstallerPaths | None = None):
        super().__init__()
        self.paths = paths or TarInstallerPaths.default()
        self.registry = AppRegistry(self.paths.registry_file)
        self.host_arch = get_host_arch()
        self.current_analysis: ArchiveAnalysis | None = None
        self._analyze_worker: AnalyzeWorker | None = None
        self._install_worker: InstallWorker | None = None
        self._id_manually_edited = False
        self._cmd_manually_edited = False

        self.setWindowTitle(f"{APP_NAME} v{__version__}")
        self.setWindowIcon(load_app_icon())
        self.resize(860, 680)
        self.setMinimumSize(720, 560)
        self.setAcceptDrops(True)

        self._build_ui()
        self._refresh_installed_apps()

        if initial_archive:
            self.load_archive(initial_archive)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(14, 12, 14, 12)
        root_layout.setSpacing(10)

        # Header
        header_row = QHBoxLayout()
        header_row.setSpacing(10)

        icon_label = QLabel()
        icon_label.setPixmap(load_app_icon().pixmap(QSize(40, 40)))
        header_row.addWidget(icon_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel(APP_NAME)
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_lbl.setFont(title_font)
        subtitle_lbl = QLabel(
            f"Installer e gestore per archivi .tar.gz / .tar.*  •  Sistema: {format_arch_name(self.host_arch)}"
        )
        subtitle_lbl.setStyleSheet("color: palette(placeholder-text);")
        title_col.addWidget(title_lbl)
        title_col.addWidget(subtitle_lbl)
        header_row.addLayout(title_col, 1)

        self.btn_open_header = QPushButton("Apri archivio...")
        self.btn_open_header.setIcon(QIcon.fromTheme("document-open"))
        self.btn_open_header.clicked.connect(self._browse_archive)
        header_row.addWidget(self.btn_open_header)

        root_layout.addLayout(header_row)

        # Tabs principali
        self.main_tabs = QTabWidget()
        root_layout.addWidget(self.main_tabs, 1)

        self.install_tab = self._build_install_tab()
        self.installed_tab = self._build_installed_tab()

        self.main_tabs.addTab(self.install_tab, QIcon.fromTheme("archive-extract"), "Installa archivio")
        self.main_tabs.addTab(self.installed_tab, QIcon.fromTheme("applications-other"), "App installate")

    def _build_install_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Drop zone
        self.drop_frame = DropFrame()
        self.drop_frame.file_dropped.connect(self.load_archive)
        drop_layout = QHBoxLayout(self.drop_frame)
        drop_layout.setContentsMargins(14, 10, 14, 10)

        self.archive_path_label = QLabel(
            "Trascina qui un file .tar.gz / .tar.xz / .tar.bz2 / .tar.zst oppure clicca \"Sfoglia...\""
        )
        self.archive_path_label.setWordWrap(True)
        drop_layout.addWidget(self.archive_path_label, 1)

        self.btn_browse = QPushButton("Sfoglia...")
        self.btn_browse.setIcon(QIcon.fromTheme("folder-open"))
        self.btn_browse.clicked.connect(self._browse_archive)
        drop_layout.addWidget(self.btn_browse)

        layout.addWidget(self.drop_frame)

        # Banner compatibilità architettura
        self.arch_banner = QFrame()
        self.arch_banner.setObjectName("archBanner")
        self.arch_banner.setVisible(False)
        banner_layout = QHBoxLayout(self.arch_banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        self.arch_banner_label = QLabel()
        self.arch_banner_label.setWordWrap(True)
        banner_font = QFont()
        banner_font.setBold(True)
        self.arch_banner_label.setFont(banner_font)
        banner_layout.addWidget(self.arch_banner_label, 1)
        layout.addWidget(self.arch_banner)

        # Card riepilogo archivio
        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("summaryFrame")
        self.summary_frame.setStyleSheet(
            "#summaryFrame { border: 1px solid palette(mid); border-radius: 8px; "
            "background: palette(base); }"
        )
        self.summary_frame.setVisible(False)
        sum_layout = QHBoxLayout(self.summary_frame)
        sum_layout.setContentsMargins(12, 10, 12, 10)
        sum_layout.setSpacing(12)

        self.preview_icon_label = QLabel()
        self.preview_icon_label.setFixedSize(56, 56)
        self.preview_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sum_layout.addWidget(self.preview_icon_label)

        info_col = QVBoxLayout()
        info_col.setSpacing(3)
        self.summary_title = QLabel()
        sf = QFont()
        sf.setPointSize(12)
        sf.setBold(True)
        self.summary_title.setFont(sf)
        self.summary_meta = QLabel()
        self.summary_meta.setWordWrap(True)
        self.summary_meta.setStyleSheet("color: palette(placeholder-text);")
        info_col.addWidget(self.summary_title)
        info_col.addWidget(self.summary_meta)
        sum_layout.addLayout(info_col, 1)

        # Azioni secondarie contestuali (install.sh / sorgenti)
        aux_col = QVBoxLayout()
        aux_col.setSpacing(6)
        self.btn_run_install_sh = QPushButton("Apri install.sh in Konsole")
        self.btn_run_install_sh.setIcon(QIcon.fromTheme("utilities-terminal"))
        self.btn_run_install_sh.setToolTip(
            "Estrae l'archivio e apre il terminale per controllare/avviare lo script install.sh originale."
        )
        self.btn_run_install_sh.clicked.connect(self._open_bundled_install_script)
        self.btn_run_install_sh.setVisible(False)
        aux_col.addWidget(self.btn_run_install_sh)

        self.btn_extract_source = QPushButton("Estrai sorgenti...")
        self.btn_extract_source.setIcon(QIcon.fromTheme("archive-extract"))
        self.btn_extract_source.clicked.connect(self._extract_source_dialog)
        self.btn_extract_source.setVisible(False)
        aux_col.addWidget(self.btn_extract_source)
        sum_layout.addLayout(aux_col)

        layout.addWidget(self.summary_frame)

        # Sub-tabs: Configurazione / Contenuto / Script & README
        self.detail_tabs = QTabWidget()
        self.detail_tabs.setEnabled(False)
        layout.addWidget(self.detail_tabs, 1)

        # --- Sub-tab 1: Configurazione ---
        config_widget = QWidget()
        config_layout = QVBoxLayout(config_widget)
        config_layout.setContentsMargins(10, 10, 10, 10)

        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.edit_app_name = QLineEdit()
        self.edit_app_name.textEdited.connect(self._on_name_edited)
        form.addRow("Nome applicazione:", self.edit_app_name)

        self.edit_app_id = QLineEdit()
        self.edit_app_id.textEdited.connect(self._on_id_edited)
        form.addRow("ID installazione:", self.edit_app_id)

        exec_row = QHBoxLayout()
        self.combo_exec = QComboBox()
        self.combo_exec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        exec_row.addWidget(self.combo_exec, 1)
        self.btn_pick_exec = QPushButton("Altro file...")
        self.btn_pick_exec.clicked.connect(self._pick_custom_executable)
        exec_row.addWidget(self.btn_pick_exec)
        form.addRow("Eseguibile principale:", exec_row)

        self.combo_category = QComboBox()
        for cat_id, cat_label in CATEGORY_ITEMS:
            self.combo_category.addItem(cat_label, cat_id)
        form.addRow("Categoria menu:", self.combo_category)

        self.edit_comment = QLineEdit()
        self.edit_comment.setPlaceholderText("Descrizione breve (opzionale)")
        form.addRow("Descrizione:", self.edit_comment)

        config_layout.addLayout(form)

        # Checkboxes
        opts_box = QVBoxLayout()
        opts_box.setSpacing(6)

        self.chk_menu = QCheckBox("Aggiungi al menu applicazioni di KDE")
        self.chk_menu.setChecked(True)
        opts_box.addWidget(self.chk_menu)

        bin_row = QHBoxLayout()
        self.chk_bin = QCheckBox("Crea comando da terminale in ~/.local/bin:")
        self.chk_bin.setChecked(True)
        self.chk_bin.toggled.connect(lambda checked: self.edit_bin_cmd.setEnabled(checked))
        bin_row.addWidget(self.chk_bin)
        self.edit_bin_cmd = QLineEdit()
        self.edit_bin_cmd.setMaximumWidth(240)
        self.edit_bin_cmd.textEdited.connect(self._on_cmd_edited)
        bin_row.addWidget(self.edit_bin_cmd)
        bin_row.addStretch(1)
        opts_box.addLayout(bin_row)

        self.chk_desktop = QCheckBox("Crea collegamento sulla Scrivania")
        self.chk_desktop.setChecked(False)
        opts_box.addWidget(self.chk_desktop)

        self.chk_terminal = QCheckBox("Esegui nel terminale (per app CLI / senza interfaccia grafica)")
        self.chk_terminal.setChecked(False)
        opts_box.addWidget(self.chk_terminal)

        config_layout.addSpacing(6)
        config_layout.addLayout(opts_box)
        config_layout.addStretch(1)

        self.detail_tabs.addTab(config_widget, "Configurazione")

        # --- Sub-tab 2: File nell'archivio ---
        files_widget = QWidget()
        files_layout = QVBoxLayout(files_widget)
        files_layout.setContentsMargins(8, 8, 8, 8)
        self.files_filter_edit = QLineEdit()
        self.files_filter_edit.setPlaceholderText("Cerca file nell'archivio...")
        self.files_filter_edit.textChanged.connect(self._filter_archive_files)
        files_layout.addWidget(self.files_filter_edit)
        self.archive_files_list = QListWidget()
        files_layout.addWidget(self.archive_files_list, 1)
        self.detail_tabs.addTab(files_widget, "Contenuto archivio")

        # --- Sub-tab 3: Script & README ---
        docs_widget = QWidget()
        docs_layout = QVBoxLayout(docs_widget)
        docs_layout.setContentsMargins(8, 8, 8, 8)
        self.docs_selector = QComboBox()
        self.docs_selector.currentIndexChanged.connect(self._on_doc_selected)
        docs_layout.addWidget(self.docs_selector)
        self.docs_viewer = QPlainTextEdit()
        self.docs_viewer.setReadOnly(True)
        mono = QFont("Monospace")
        mono.setStyleHint(QFont.StyleHint.TypeWriter)
        self.docs_viewer.setFont(mono)
        docs_layout.addWidget(self.docs_viewer, 1)
        self._docs_entries: list[tuple[str, str]] = []
        self.detail_tabs.addTab(docs_widget, "Script / README")

        # Barra inferiore: progresso + bottone Installa
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        prog_col = QVBoxLayout()
        prog_col.setSpacing(3)
        self.status_label = QLabel("Seleziona un archivio .tar.gz per iniziare.")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(16)
        prog_col.addWidget(self.status_label)
        prog_col.addWidget(self.progress_bar)
        bottom_row.addLayout(prog_col, 1)

        self.btn_install = QPushButton("Installa applicazione")
        self.btn_install.setIcon(QIcon.fromTheme("download"))
        self.btn_install.setMinimumHeight(38)
        self.btn_install.setMinimumWidth(190)
        self.btn_install.setEnabled(False)
        self.btn_install.clicked.connect(self._start_install)
        bottom_row.addWidget(self.btn_install)

        layout.addLayout(bottom_row)
        return page

    def _build_installed_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        self.installed_search = QLineEdit()
        self.installed_search.setPlaceholderText("Cerca tra le app installate...")
        self.installed_search.textChanged.connect(self._refresh_installed_apps)
        top_bar.addWidget(self.installed_search, 1)

        btn_refresh = QPushButton("Aggiorna")
        btn_refresh.setIcon(QIcon.fromTheme("view-refresh"))
        btn_refresh.clicked.connect(self._refresh_installed_apps)
        top_bar.addWidget(btn_refresh)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, 1)

        self.installed_tree = QTreeWidget()
        self.installed_tree.setHeaderLabels(["Applicazione", "Versione", "Architettura", "Dimensione", "Installata il"])
        self.installed_tree.setRootIsDecorated(False)
        self.installed_tree.setAlternatingRowColors(True)
        self.installed_tree.setIconSize(QSize(28, 28))
        header = self.installed_tree.header()
        if header is not None:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.installed_tree.itemSelectionChanged.connect(self._on_installed_selection_changed)
        splitter.addWidget(self.installed_tree)

        self.installed_detail = QPlainTextEdit()
        self.installed_detail.setReadOnly(True)
        self.installed_detail.setMaximumHeight(130)
        self.installed_detail.setPlaceholderText("Seleziona un'applicazione per vedere i dettagli e i percorsi.")
        splitter.addWidget(self.installed_detail)
        splitter.setSizes([380, 120])

        btn_row = QHBoxLayout()
        self.btn_launch_app = QPushButton("Avvia")
        self.btn_launch_app.setIcon(QIcon.fromTheme("media-playback-start"))
        self.btn_launch_app.setEnabled(False)
        self.btn_launch_app.clicked.connect(self._launch_selected_app)
        btn_row.addWidget(self.btn_launch_app)

        self.btn_open_dir = QPushButton("Apri cartella")
        self.btn_open_dir.setIcon(QIcon.fromTheme("folder-open"))
        self.btn_open_dir.setEnabled(False)
        self.btn_open_dir.clicked.connect(self._open_selected_app_dir)
        btn_row.addWidget(self.btn_open_dir)

        btn_row.addStretch(1)

        self.btn_uninstall_app = QPushButton("Disinstalla")
        self.btn_uninstall_app.setIcon(QIcon.fromTheme("edit-delete"))
        self.btn_uninstall_app.setEnabled(False)
        self.btn_uninstall_app.clicked.connect(self._uninstall_selected_app)
        btn_row.addWidget(self.btn_uninstall_app)

        layout.addLayout(btn_row)
        return page

    def closeEvent(self, event) -> None:
        if self._install_worker and self._install_worker.isRunning():
            QMessageBox.information(
                self,
                APP_NAME,
                "Attendi il completamento dell'installazione in corso prima di chiudere.",
            )
            event.ignore()
            return
        if self._analyze_worker and self._analyze_worker.isRunning():
            self._analyze_worker.wait(2000)
        event.accept()

    # --- Drag & drop a livello di finestra intera ---
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and is_supported_archive(url.toLocalFile()):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile() and is_supported_archive(url.toLocalFile()):
                self.main_tabs.setCurrentIndex(0)
                self.load_archive(url.toLocalFile())
                event.acceptProposedAction()
                return
        event.ignore()

    # --- Azioni analisi archivio ---
    def _browse_archive(self) -> None:
        start_dir = str(resolve_downloads_dir())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleziona archivio .tar.gz / .tar.*",
            start_dir,
            ARCHIVE_FILE_FILTER,
        )
        if file_path:
            self.main_tabs.setCurrentIndex(0)
            self.load_archive(file_path)

    def load_archive(self, archive_path: str) -> None:
        if self._analyze_worker and self._analyze_worker.isRunning():
            return
        if self._install_worker and self._install_worker.isRunning():
            return

        p = Path(archive_path).expanduser()
        if not p.is_file():
            QMessageBox.warning(self, APP_NAME, f"File non trovato:\n{p}")
            return

        self.current_analysis = None
        self.archive_path_label.setText(f"Archivio: {p}")
        self.status_label.setText(f"Analisi in corso di {p.name}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminato
        self.btn_install.setEnabled(False)
        self.detail_tabs.setEnabled(False)
        self.summary_frame.setVisible(False)
        self.arch_banner.setVisible(False)

        self._analyze_worker = AnalyzeWorker(str(p))
        self._analyze_worker.finished_ok.connect(self._on_analysis_ready)
        self._analyze_worker.failed.connect(self._on_analysis_failed)
        self._analyze_worker.start()

    def _on_analysis_failed(self, err: str) -> None:
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.status_label.setText("Errore durante l'analisi dell'archivio.")
        QMessageBox.critical(self, "Errore analisi archivio", err)

    def _on_analysis_ready(self, analysis: ArchiveAnalysis) -> None:
        self.current_analysis = analysis
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._id_manually_edited = False
        self._cmd_manually_edited = False

        # Banner architettura
        self._apply_arch_banner(analysis)

        # Card riepilogo
        self.summary_frame.setVisible(True)
        ver_str = f" v{analysis.version}" if analysis.version else ""
        self.summary_title.setText(f"{analysis.app_name}{ver_str}")

        kind_labels = {
            PackageKind.BINARY_APP: "Applicazione binaria",
            PackageKind.SCRIPT_APP: "Applicazione script",
            PackageKind.SOURCE_CODE: "Codice sorgente (da compilare)",
            PackageKind.ARCHIVE_OTHER: "Archivio generico",
        }
        kind_text = kind_labels.get(analysis.package_kind, "Archivio")
        arches_text = ", ".join(analysis.detected_arches) if analysis.detected_arches else "nessun binario ELF"
        self.summary_meta.setText(
            f"{kind_text}  •  Architettura archivio: {arches_text}  •  "
            f"{analysis.total_files} file ({format_bytes(analysis.uncompressed_size)} estratti, "
            f"{format_bytes(analysis.archive_size)} compressi)"
        )

        # Preview icona
        if analysis.best_icon is not None:
            pm = pixmap_from_icon_bytes(analysis.best_icon.data, analysis.best_icon.ext, size=52)
            if not pm.isNull():
                self.preview_icon_label.setPixmap(pm)
            else:
                self.preview_icon_label.setPixmap(QIcon.fromTheme("package-x-generic").pixmap(48, 48))
        else:
            self.preview_icon_label.setPixmap(QIcon.fromTheme("package-x-generic").pixmap(48, 48))

        # Bottoni secondari (install.sh / sorgenti)
        self.btn_run_install_sh.setVisible(bool(analysis.install_scripts))
        if analysis.install_scripts:
            self.btn_run_install_sh.setText(f"Apri {analysis.install_scripts[0].rel_path} in Konsole")
        self.btn_extract_source.setVisible(analysis.package_kind == PackageKind.SOURCE_CODE)

        # Popola configurazione
        self.detail_tabs.setEnabled(True)
        self.edit_app_name.setText(analysis.app_name)
        self.edit_app_id.setText(analysis.app_slug)
        self.edit_bin_cmd.setText(analysis.app_slug)
        self.edit_comment.setText(analysis.comment)
        self.chk_terminal.setChecked(analysis.terminal_app)

        # Categoria
        cat_idx = 0
        for idx, (cat_id, _) in enumerate(CATEGORY_ITEMS):
            if cat_id == analysis.category:
                cat_idx = idx
                break
        self.combo_category.setCurrentIndex(cat_idx)

        # Eseguibili
        self.combo_exec.clear()
        for cand in analysis.executables:
            self.combo_exec.addItem(cand.display_label, cand.rel_path)
        if analysis.recommended_executable:
            for i in range(self.combo_exec.count()):
                if self.combo_exec.itemData(i) == analysis.recommended_executable:
                    self.combo_exec.setCurrentIndex(i)
                    break

        # Lista file
        self.detail_tabs.setTabText(1, f"Contenuto ({len(analysis.file_list)} file)")
        self.files_filter_edit.clear()
        self._filter_archive_files("")

        # Script / README
        self._docs_entries.clear()
        self.docs_selector.clear()
        for sc in analysis.install_scripts:
            label = f"Script: {sc.rel_path}"
            if sc.uses_sudo:
                label += " (usa sudo/root)"
            self._docs_entries.append((label, sc.content))
        if analysis.readme_text and analysis.readme_path:
            self._docs_entries.append((f"README: {analysis.readme_path}", analysis.readme_text))

        if self._docs_entries:
            for label, _ in self._docs_entries:
                self.docs_selector.addItem(label)
            self.docs_selector.setCurrentIndex(0)
            self._on_doc_selected(0)
            self.detail_tabs.setTabText(2, f"Script / README ({len(self._docs_entries)})")
        else:
            self.docs_viewer.setPlainText("Nessuno script install.sh o file README trovato nell'archivio.")
            self.detail_tabs.setTabText(2, "Script / README")

        # Stato bottone Installa
        has_exec = self.combo_exec.count() > 0
        if analysis.package_kind == PackageKind.SOURCE_CODE and not has_exec:
            self.btn_install.setEnabled(False)
            self.status_label.setText(
                "Archivio di codice sorgente rilevato: usa \"Estrai sorgenti...\" per estrarlo e compilarlo."
            )
        elif analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            self.btn_install.setEnabled(has_exec)
            self.btn_install.setText("Installa comunque (sconsigliato)")
            self.status_label.setText(
                "Attenzione: architettura incompatibile con questo PC!"
            )
        else:
            self.btn_install.setEnabled(has_exec)
            self.btn_install.setText("Installa applicazione")
            if has_exec:
                self.status_label.setText(
                    f"Pronto per l'installazione in {self.paths.apps_dir / analysis.app_slug}"
                )
            else:
                self.status_label.setText(
                    "Nessun eseguibile rilevato automaticamente: scegli un file con \"Altro file...\"."
                )

    def _apply_arch_banner(self, analysis: ArchiveAnalysis) -> None:
        self.arch_banner.setVisible(True)
        compat = analysis.arch_compatibility
        if compat in (ArchCompatibility.COMPATIBLE, ArchCompatibility.ARCH_INDEPENDENT):
            border, bg = "#16a34a", "rgba(22, 163, 74, 0.14)"
            prefix = "✓ "
        elif compat == ArchCompatibility.INCOMPATIBLE:
            border, bg = "#dc2626", "rgba(220, 38, 38, 0.16)"
            prefix = "✕ "
        else:
            border, bg = "#d97706", "rgba(217, 119, 6, 0.15)"
            prefix = "⚠ "

        self.arch_banner.setStyleSheet(
            f"#archBanner {{ border: 1px solid {border}; border-left: 5px solid {border}; "
            f"border-radius: 6px; background: {bg}; }}"
        )
        msg = prefix + analysis.arch_message
        if analysis.install_scripts:
            msg += (
                f"\nℹ Questo archivio include anche '{analysis.install_scripts[0].rel_path}': "
                "l'installazione standard di TarInstaller isola l'app nella tua home senza toccare file di sistema."
            )
        self.arch_banner_label.setText(msg)

    def _on_name_edited(self, text: str) -> None:
        s = slugify(text)
        if not self._id_manually_edited:
            self.edit_app_id.setText(s)
        if not self._cmd_manually_edited:
            self.edit_bin_cmd.setText(s)

    def _on_id_edited(self, _text: str) -> None:
        self._id_manually_edited = True

    def _on_cmd_edited(self, _text: str) -> None:
        self._cmd_manually_edited = True

    def _pick_custom_executable(self) -> None:
        if not self.current_analysis:
            return
        dlg = FilePickerDialog(self.current_analysis.file_list, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_file:
            rel = dlg.selected_file
            for i in range(self.combo_exec.count()):
                if self.combo_exec.itemData(i) == rel:
                    self.combo_exec.setCurrentIndex(i)
                    self.btn_install.setEnabled(True)
                    return
            self.combo_exec.insertItem(0, f"{rel} [selezionato manualmente]", rel)
            self.combo_exec.setCurrentIndex(0)
            self.btn_install.setEnabled(True)

    def _filter_archive_files(self, text: str) -> None:
        self.archive_files_list.clear()
        if not self.current_analysis:
            return
        q = text.strip().lower()
        shown = 0
        limit = 1000
        for rel in self.current_analysis.file_list:
            if not q or q in rel.lower():
                self.archive_files_list.addItem(rel)
                shown += 1
                if shown >= limit:
                    self.archive_files_list.addItem(
                        f"... (mostrati i primi {limit} file corrispondenti)"
                    )
                    break

    def _on_doc_selected(self, idx: int) -> None:
        if 0 <= idx < len(self._docs_entries):
            self.docs_viewer.setPlainText(self._docs_entries[idx][1])

    # --- Installazione ---
    def _start_install(self) -> None:
        if not self.current_analysis:
            return
        if self._install_worker and self._install_worker.isRunning():
            return

        analysis = self.current_analysis
        app_name = self.edit_app_name.text().strip()
        app_id = slugify(self.edit_app_id.text().strip() or app_name)
        exec_rel = self.combo_exec.currentData()

        if not app_name:
            QMessageBox.warning(self, APP_NAME, "Inserisci un nome per l'applicazione.")
            return
        if not exec_rel:
            QMessageBox.warning(self, APP_NAME, "Seleziona un file eseguibile prima di installare.")
            return

        allow_incompat = False
        if analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            reply = QMessageBox.warning(
                self,
                "Architettura incompatibile!",
                f"{analysis.arch_message}\n\n"
                "Vuoi davvero installare questo archivio comunque? Il programma quasi certamente non potrà avviarsi su questo PC.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            allow_incompat = True

        overwrite = False
        existing = self.registry.get(app_id)
        if existing is not None:
            reply = QMessageBox.question(
                self,
                "Applicazione già installata",
                f"Esiste già un'installazione di \"{existing.app_name}\" (ID: {app_id}).\n"
                "Vuoi sostituirla (aggiornamento)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            overwrite = True

        options = InstallOptions(
            archive_path=analysis.archive_path,
            app_name=app_name,
            app_id=app_id,
            version=analysis.version,
            comment=self.edit_comment.text().strip(),
            executable_rel_path=str(exec_rel),
            exec_args=analysis.exec_args,
            category=str(self.combo_category.currentData() or "Utility"),
            terminal=self.chk_terminal.isChecked(),
            startup_wm_class=analysis.startup_wm_class,
            create_menu_entry=self.chk_menu.isChecked(),
            create_bin_symlink=self.chk_bin.isChecked(),
            bin_command_name=self.edit_bin_cmd.text().strip() or app_id,
            create_desktop_shortcut=self.chk_desktop.isChecked(),
            overwrite_existing=overwrite,
            allow_incompatible_arch=allow_incompat,
        )

        self.btn_install.setEnabled(False)
        self.btn_browse.setEnabled(False)
        self.btn_open_header.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(5)
        self.status_label.setText("Installazione in corso...")

        self._install_worker = InstallWorker(options, analysis, self.paths)
        self._install_worker.progress.connect(self._on_install_progress)
        self._install_worker.finished_ok.connect(self._on_install_finished)
        self._install_worker.failed.connect(self._on_install_failed)
        self._install_worker.start()

    def _on_install_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.status_label.setText(msg)

    def _on_install_failed(self, err: str) -> None:
        self.btn_install.setEnabled(True)
        self.btn_browse.setEnabled(True)
        self.btn_open_header.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_label.setText("Installazione fallita.")
        QMessageBox.critical(self, "Errore durante l'installazione", err)

    def _on_install_finished(self, result: InstallResult) -> None:
        self.btn_install.setEnabled(True)
        self.btn_browse.setEnabled(True)
        self.btn_open_header.setEnabled(True)
        self.progress_bar.setValue(100)
        self._refresh_installed_apps()

        app = result.installed_app
        self.status_label.setText(f"{app.app_name} installato con successo!")

        lines = [
            f"<b>{app.app_name}</b> è stato installato correttamente!",
            f"<br><b>Cartella:</b> <code>{app.install_dir}</code>",
            f"<b>Eseguibile:</b> <code>{app.executable_path}</code>",
        ]
        if app.bin_symlink:
            lines.append(f"<b>Comando terminale:</b> <code>{Path(app.bin_symlink).name}</code>")
        if app.desktop_file:
            lines.append("<b>Menu KDE:</b> voce aggiunta nel menu Applicazioni.")
        if app.desktop_shortcut:
            lines.append(f"<b>Scrivania:</b> <code>{app.desktop_shortcut}</code>")

        if result.missing_libraries:
            libs_html = "<br>".join(f"• <code>{lib}</code>" for lib in result.missing_libraries)
            lines.append(
                "<br><span style='color:#d97706'><b>Attenzione — librerie di sistema mancanti (ldd):</b></span><br>"
                f"{libs_html}<br>"
                "<i>Su CachyOS/Arch puoi cercare i pacchetti con: <code>pacman -F &lt;nome_libreria&gt;</code></i>"
            )
        if result.warnings:
            warn_html = "<br>".join(f"• {w}" for w in result.warnings)
            lines.append(f"<br><b>Avvisi:</b><br>{warn_html}")

        box = QMessageBox(self)
        box.setWindowTitle("Installazione completata")
        box.setIcon(QMessageBox.Icon.Information)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText("<br>".join(lines))
        btn_launch = box.addButton("Avvia ora", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()

        if box.clickedButton() == btn_launch:
            try:
                launch_installed_app(app)
            except Exception as exc:
                QMessageBox.warning(self, APP_NAME, f"Impossibile avviare {app.app_name}:\n{exc}")

    # --- Azioni ausiliarie (install.sh / sorgenti) ---
    def _open_bundled_install_script(self) -> None:
        if not self.current_analysis or not self.current_analysis.install_scripts:
            return
        analysis = self.current_analysis
        if analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            reply = QMessageBox.warning(
                self,
                "Architettura incompatibile",
                f"{analysis.arch_message}\n\n"
                "Vuoi davvero estrarre questo archivio e aprire Konsole per lo script di installazione?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        script = analysis.install_scripts[0]
        try:
            staged = stage_archive(analysis.archive_path, analysis, paths=self.paths)
            launch_install_script_in_terminal(staged, script.rel_path, script.has_install_flag)
            self.status_label.setText(f"Archivio estratto in {staged} e aperto in Konsole.")
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Errore durante l'estrazione:\n{exc}")

    def _extract_source_dialog(self) -> None:
        if not self.current_analysis:
            return
        target = QFileDialog.getExistingDirectory(
            self,
            "Scegli cartella di destinazione per i sorgenti",
            str(Path.home()),
        )
        if not target:
            return
        dest = Path(target) / self.current_analysis.app_slug
        try:
            staged = stage_archive(
                self.current_analysis.archive_path,
                self.current_analysis,
                dest_dir=dest,
                paths=self.paths,
            )
            open_in_file_manager(staged)
            QMessageBox.information(
                self,
                "Sorgenti estratti",
                f"I sorgenti sono stati estratti in:\n{staged}",
            )
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Errore estrazione sorgenti:\n{exc}")

    # --- Gestione App Installate ---
    def _refresh_installed_apps(self) -> None:
        apps = self.registry.load_all()
        self.main_tabs.setTabText(1, f"App installate ({len(apps)})")

        q = self.installed_search.text().strip().lower() if hasattr(self, "installed_search") else ""
        self.installed_tree.clear()
        for app in apps:
            if q and q not in app.app_name.lower() and q not in app.app_id.lower():
                continue
            item = QTreeWidgetItem(
                [
                    app.app_name,
                    app.version or "—",
                    app.arch,
                    format_bytes(app.installed_size),
                    app.installed_at.replace("T", " "),
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, app.app_id)
            pm = pixmap_from_file(app.primary_icon, size=28)
            if not pm.isNull():
                item.setIcon(0, QIcon(pm))
            else:
                item.setIcon(0, QIcon.fromTheme("application-x-executable"))
            self.installed_tree.addTopLevelItem(item)

        self._on_installed_selection_changed()

    def _get_selected_installed_app(self) -> InstalledApp | None:
        items = self.installed_tree.selectedItems()
        if not items:
            return None
        app_id = items[0].data(0, Qt.ItemDataRole.UserRole)
        return self.registry.get(app_id) if app_id else None

    def _on_installed_selection_changed(self) -> None:
        app = self._get_selected_installed_app()
        enabled = app is not None
        self.btn_launch_app.setEnabled(enabled)
        self.btn_open_dir.setEnabled(enabled)
        self.btn_uninstall_app.setEnabled(enabled)
        if app is None:
            self.installed_detail.clear()
            return
        details = [
            f"ID: {app.app_id}",
            f"Cartella: {app.install_dir}",
            f"Eseguibile: {app.executable_path}",
            f"Archivio di origine: {app.source_archive}",
        ]
        if app.bin_symlink:
            details.append(f"Comando terminale: {app.bin_symlink}")
        if app.desktop_file:
            details.append(f"Voce menu KDE: {app.desktop_file}")
        if app.desktop_shortcut:
            details.append(f"Collegamento Scrivania: {app.desktop_shortcut}")
        self.installed_detail.setPlainText("\n".join(details))

    def _launch_selected_app(self) -> None:
        app = self._get_selected_installed_app()
        if not app:
            return
        try:
            launch_installed_app(app)
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Errore avvio {app.app_name}:\n{exc}")

    def _open_selected_app_dir(self) -> None:
        app = self._get_selected_installed_app()
        if app:
            open_in_file_manager(app.install_dir)

    def _uninstall_selected_app(self) -> None:
        app = self._get_selected_installed_app()
        if not app:
            return
        reply = QMessageBox.question(
            self,
            "Conferma disinstallazione",
            f"Vuoi disinstallare completamente \"{app.app_name}\"?\n\n"
            f"Verranno rimossi:\n"
            f"• Cartella: {app.install_dir}\n"
            f"• Voce menu, icone e collegamenti creati da TarInstaller",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            uninstall_app(app.app_id, paths=self.paths, refresh_caches=True)
            self._refresh_installed_apps()
            QMessageBox.information(
                self,
                "Disinstallazione completata",
                f"\"{app.app_name}\" è stato rimosso completamente.",
            )
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Errore durante la disinstallazione:\n{exc}")


def run_gui(initial_archive: str | None = None) -> int:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("tar-installer")
    app.setWindowIcon(load_app_icon())

    window = TarInstallerWindow(initial_archive=initial_archive)
    window.show()
    return app.exec()
