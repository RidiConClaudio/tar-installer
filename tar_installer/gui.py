"""Native PyQt6 GUI (KDE Plasma friendly) for TarInstaller with live EN/IT localization."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QFont, QIcon, QPainter, QPixmap
try:
    from PyQt6.QtSvg import QSvgRenderer
except ImportError:  # Optional on Debian/Ubuntu when python3-pyqt6.qtsvg is not installed
    QSvgRenderer = None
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
    analyze_archive,
    evaluate_arch_compatibility,
    format_arch_name,
    get_host_arch,
    is_supported_archive,
    slugify,
)
from .i18n import get_language, set_language, tr
from .installer import (
    AppRegistry,
    TarInstallerPaths,
    detect_distro_lib_search_hint,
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
    InstalledApp,
    InstallOptions,
    InstallResult,
    PackageKind,
)

CATEGORY_IDS: tuple[str, ...] = (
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
)


def pixmap_from_icon_bytes(data: bytes, ext: str, size: int = 56) -> QPixmap:
    """Render an SVG or raster icon into a sharp QPixmap."""
    if ext.lower() == ".svg" and QSvgRenderer is not None:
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
        Path(__file__).resolve().parent / "data" / "tar-installer.svg",
        Path(__file__).resolve().parent.parent / "assets" / "tar-installer.svg",
        Path.home() / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "tar-installer.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/tar-installer.svg"),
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
    """Dialog to pick any file inside the archive as the main executable."""

    def __init__(self, files: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("gui.dlg.pick_exec_title"))
        self.resize(560, 420)
        self._all_files = files
        self.selected_file: str | None = None

        layout = QVBoxLayout(self)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("gui.placeholder.filter_files"))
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
    """Drag-and-drop area for tar archives."""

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
        self.resize(880, 720)
        self.setMinimumSize(740, 620)
        self.setAcceptDrops(True)

        self._build_ui()
        self._retranslate_ui()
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
        self.subtitle_lbl = QLabel()
        self.subtitle_lbl.setStyleSheet("color: palette(placeholder-text);")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        header_row.addLayout(title_col, 1)

        self.lang_combo = QComboBox()
        self.lang_combo.addItem("EN", "en")
        self.lang_combo.addItem("IT", "it")
        self.lang_combo.setFixedWidth(64)
        cur_lang = get_language()
        self.lang_combo.setCurrentIndex(1 if cur_lang == "it" else 0)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)
        header_row.addWidget(self.lang_combo)

        self.btn_open_header = QPushButton()
        self.btn_open_header.setIcon(QIcon.fromTheme("document-open"))
        self.btn_open_header.clicked.connect(self._browse_archive)
        header_row.addWidget(self.btn_open_header)

        root_layout.addLayout(header_row)

        # Main tabs
        self.main_tabs = QTabWidget()
        root_layout.addWidget(self.main_tabs, 1)

        self.install_tab = self._build_install_tab()
        self.installed_tab = self._build_installed_tab()

        self.main_tabs.addTab(self.install_tab, QIcon.fromTheme("archive-extract"), "")
        self.main_tabs.addTab(self.installed_tab, QIcon.fromTheme("applications-other"), "")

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

        self.archive_path_label = QLabel()
        self.archive_path_label.setWordWrap(True)
        drop_layout.addWidget(self.archive_path_label, 1)

        self.btn_browse = QPushButton()
        self.btn_browse.setIcon(QIcon.fromTheme("folder-open"))
        self.btn_browse.clicked.connect(self._browse_archive)
        drop_layout.addWidget(self.btn_browse)

        layout.addWidget(self.drop_frame)

        # Architecture compatibility banner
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

        # Archive summary card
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

        aux_col = QVBoxLayout()
        aux_col.setSpacing(6)
        self.btn_run_install_sh = QPushButton()
        self.btn_run_install_sh.setIcon(QIcon.fromTheme("utilities-terminal"))
        self.btn_run_install_sh.clicked.connect(self._open_bundled_install_script)
        self.btn_run_install_sh.setVisible(False)
        aux_col.addWidget(self.btn_run_install_sh)

        self.btn_extract_source = QPushButton()
        self.btn_extract_source.setIcon(QIcon.fromTheme("archive-extract"))
        self.btn_extract_source.clicked.connect(self._extract_source_dialog)
        self.btn_extract_source.setVisible(False)
        aux_col.addWidget(self.btn_extract_source)
        sum_layout.addLayout(aux_col)

        layout.addWidget(self.summary_frame)

        # Sub-tabs: Configuration / Contents / Script & README
        self.detail_tabs = QTabWidget()
        self.detail_tabs.setEnabled(False)
        layout.addWidget(self.detail_tabs, 1)

        # --- Sub-tab 1: Configuration ---
        config_widget = QWidget()
        config_layout = QVBoxLayout(config_widget)
        config_layout.setContentsMargins(10, 10, 10, 10)

        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.lbl_app_name = QLabel()
        self.edit_app_name = QLineEdit()
        self.edit_app_name.textEdited.connect(self._on_name_edited)
        form.addRow(self.lbl_app_name, self.edit_app_name)

        self.lbl_app_id = QLabel()
        self.edit_app_id = QLineEdit()
        self.edit_app_id.textEdited.connect(self._on_id_edited)
        form.addRow(self.lbl_app_id, self.edit_app_id)

        self.lbl_exec = QLabel()
        exec_row = QHBoxLayout()
        self.combo_exec = QComboBox()
        self.combo_exec.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        exec_row.addWidget(self.combo_exec, 1)
        self.btn_pick_exec = QPushButton()
        self.btn_pick_exec.clicked.connect(self._pick_custom_executable)
        exec_row.addWidget(self.btn_pick_exec)
        form.addRow(self.lbl_exec, exec_row)

        self.lbl_category = QLabel()
        self.combo_category = QComboBox()
        for cat_id in CATEGORY_IDS:
            self.combo_category.addItem(cat_id, cat_id)
        form.addRow(self.lbl_category, self.combo_category)

        self.lbl_comment = QLabel()
        self.edit_comment = QLineEdit()
        form.addRow(self.lbl_comment, self.edit_comment)

        config_layout.addLayout(form)

        opts_box = QVBoxLayout()
        opts_box.setSpacing(6)

        self.chk_menu = QCheckBox()
        self.chk_menu.setChecked(True)
        opts_box.addWidget(self.chk_menu)

        bin_row = QHBoxLayout()
        self.chk_bin = QCheckBox()
        self.chk_bin.setChecked(True)
        self.chk_bin.toggled.connect(lambda checked: self.edit_bin_cmd.setEnabled(checked))
        bin_row.addWidget(self.chk_bin)
        self.edit_bin_cmd = QLineEdit()
        self.edit_bin_cmd.setMaximumWidth(240)
        self.edit_bin_cmd.textEdited.connect(self._on_cmd_edited)
        bin_row.addWidget(self.edit_bin_cmd)
        bin_row.addStretch(1)
        opts_box.addLayout(bin_row)

        self.chk_desktop = QCheckBox()
        self.chk_desktop.setChecked(False)
        opts_box.addWidget(self.chk_desktop)

        self.chk_terminal = QCheckBox()
        self.chk_terminal.setChecked(False)
        opts_box.addWidget(self.chk_terminal)

        config_layout.addSpacing(6)
        config_layout.addLayout(opts_box)
        config_layout.addStretch(1)

        self.detail_tabs.addTab(config_widget, "")

        # --- Sub-tab 2: Contents ---
        files_widget = QWidget()
        files_layout = QVBoxLayout(files_widget)
        files_layout.setContentsMargins(8, 8, 8, 8)
        self.files_filter_edit = QLineEdit()
        self.files_filter_edit.textChanged.connect(self._filter_archive_files)
        files_layout.addWidget(self.files_filter_edit)
        self.archive_files_list = QListWidget()
        files_layout.addWidget(self.archive_files_list, 1)
        self.detail_tabs.addTab(files_widget, "")

        # --- Sub-tab 3: Script / README ---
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
        self.detail_tabs.addTab(docs_widget, "")

        # Bottom action bar
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        prog_col = QVBoxLayout()
        prog_col.setSpacing(3)
        self.status_label = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(16)
        prog_col.addWidget(self.status_label)
        prog_col.addWidget(self.progress_bar)
        bottom_row.addLayout(prog_col, 1)

        self.btn_install = QPushButton()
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
        self.installed_search.textChanged.connect(self._refresh_installed_apps)
        top_bar.addWidget(self.installed_search, 1)

        self.btn_refresh = QPushButton()
        self.btn_refresh.setIcon(QIcon.fromTheme("view-refresh"))
        self.btn_refresh.clicked.connect(self._refresh_installed_apps)
        top_bar.addWidget(self.btn_refresh)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, 1)

        self.installed_tree = QTreeWidget()
        self.installed_tree.setColumnCount(5)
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
        splitter.addWidget(self.installed_detail)
        splitter.setSizes([400, 130])

        btn_row = QHBoxLayout()
        self.btn_launch_app = QPushButton()
        self.btn_launch_app.setIcon(QIcon.fromTheme("media-playback-start"))
        self.btn_launch_app.setEnabled(False)
        self.btn_launch_app.clicked.connect(self._launch_selected_app)
        btn_row.addWidget(self.btn_launch_app)

        self.btn_open_dir = QPushButton()
        self.btn_open_dir.setIcon(QIcon.fromTheme("folder-open"))
        self.btn_open_dir.setEnabled(False)
        self.btn_open_dir.clicked.connect(self._open_selected_app_dir)
        btn_row.addWidget(self.btn_open_dir)

        btn_row.addStretch(1)

        self.btn_uninstall_app = QPushButton()
        self.btn_uninstall_app.setIcon(QIcon.fromTheme("edit-delete"))
        self.btn_uninstall_app.setEnabled(False)
        self.btn_uninstall_app.clicked.connect(self._uninstall_selected_app)
        btn_row.addWidget(self.btn_uninstall_app)

        layout.addLayout(btn_row)
        return page

    def _on_language_changed(self, _index: int) -> None:
        lang = str(self.lang_combo.currentData() or "en")
        set_language(lang)
        self._retranslate_ui()

    def _retranslate_ui(self) -> None:
        self.subtitle_lbl.setText(tr("gui.subtitle", host_arch=format_arch_name(self.host_arch)))
        self.btn_open_header.setText(tr("gui.btn.open_archive"))
        self.main_tabs.setTabText(0, tr("gui.tab.install"))
        self.btn_browse.setText(tr("gui.btn.browse"))
        self.btn_run_install_sh.setToolTip(tr("gui.tip.open_script"))
        self.btn_extract_source.setText(tr("gui.btn.extract_source"))

        self.detail_tabs.setTabText(0, tr("gui.subtab.config"))
        self.lbl_app_name.setText(tr("gui.label.app_name"))
        self.lbl_app_id.setText(tr("gui.label.app_id"))
        self.lbl_exec.setText(tr("gui.label.exec"))
        self.btn_pick_exec.setText(tr("gui.btn.other_file"))
        self.lbl_category.setText(tr("gui.label.category"))
        self.lbl_comment.setText(tr("gui.label.comment"))
        self.edit_comment.setPlaceholderText(tr("gui.placeholder.comment"))

        for idx, cat_id in enumerate(CATEGORY_IDS):
            self.combo_category.setItemText(idx, tr(f"cat.{cat_id}"))

        self.chk_menu.setText(tr("gui.chk.menu"))
        self.chk_bin.setText(tr("gui.chk.bin"))
        self.chk_desktop.setText(tr("gui.chk.desktop"))
        self.chk_terminal.setText(tr("gui.chk.terminal"))

        self.files_filter_edit.setPlaceholderText(tr("gui.placeholder.filter_files"))
        self.installed_search.setPlaceholderText(tr("gui.placeholder.search_installed"))
        self.btn_refresh.setText(tr("gui.btn.refresh"))
        self.installed_tree.setHeaderLabels(
            [
                tr("gui.col.app"),
                tr("gui.col.version"),
                tr("gui.col.arch"),
                tr("gui.col.size"),
                tr("gui.col.date"),
            ]
        )
        self.installed_detail.setPlaceholderText(tr("gui.placeholder.detail"))
        self.btn_launch_app.setText(tr("gui.btn.launch"))
        self.btn_open_dir.setText(tr("gui.btn.open_dir"))
        self.btn_uninstall_app.setText(tr("gui.btn.uninstall"))

        if self.current_analysis is None:
            self.archive_path_label.setText(tr("gui.drop_hint"))
            self.status_label.setText(tr("gui.status.select"))
            self.btn_install.setText(tr("gui.btn.install"))
            self.detail_tabs.setTabText(1, tr("gui.subtab.contents"))
            self.detail_tabs.setTabText(2, tr("gui.subtab.docs"))
            self.docs_viewer.setPlainText(tr("gui.docs.empty"))
        else:
            # Re-evaluate localized arch message and refresh current archive view
            a = self.current_analysis
            a.arch_compatibility, a.arch_message = evaluate_arch_compatibility(
                host_arch=a.host_arch,
                detected_arches=a.detected_arches,
                has_scripts=any(e.kind == "script" and not e.is_helper_or_installer for e in a.executables),
                is_source=(a.package_kind == PackageKind.SOURCE_CODE),
            )
            self.archive_path_label.setText(tr("gui.archive_prefix", path=a.archive_path))
            self._render_analysis_texts(a)

        self._refresh_installed_apps()

    def closeEvent(self, event) -> None:
        if self._install_worker and self._install_worker.isRunning():
            QMessageBox.information(self, APP_NAME, tr("gui.dlg.close_busy"))
            event.ignore()
            return
        if self._analyze_worker and self._analyze_worker.isRunning():
            self._analyze_worker.wait(2000)
        event.accept()

    # --- Window-wide drag & drop ---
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

    # --- Archive analysis ---
    def _browse_archive(self) -> None:
        start_dir = str(resolve_downloads_dir())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("gui.dlg.browse_title"),
            start_dir,
            tr("gui.filter"),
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
            QMessageBox.warning(self, APP_NAME, tr("gui.dlg.file_not_found", path=p))
            return

        self.current_analysis = None
        self.archive_path_label.setText(tr("gui.archive_prefix", path=p))
        self.status_label.setText(tr("gui.status.analyzing", name=p.name))
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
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
        self.status_label.setText(tr("gui.status.analysis_err"))
        QMessageBox.critical(self, tr("gui.dlg.analysis_err_title"), err)

    def _on_analysis_ready(self, analysis: ArchiveAnalysis) -> None:
        self.current_analysis = analysis
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._id_manually_edited = False
        self._cmd_manually_edited = False

        # Icon preview
        if analysis.best_icon is not None:
            pm = pixmap_from_icon_bytes(analysis.best_icon.data, analysis.best_icon.ext, size=52)
            if not pm.isNull():
                self.preview_icon_label.setPixmap(pm)
            else:
                self.preview_icon_label.setPixmap(QIcon.fromTheme("package-x-generic").pixmap(48, 48))
        else:
            self.preview_icon_label.setPixmap(QIcon.fromTheme("package-x-generic").pixmap(48, 48))

        # Populate editable config fields
        self.detail_tabs.setEnabled(True)
        self.edit_app_name.setText(analysis.app_name)
        self.edit_app_id.setText(analysis.app_slug)
        self.edit_bin_cmd.setText(analysis.app_slug)
        self.edit_comment.setText(analysis.comment)
        self.chk_terminal.setChecked(analysis.terminal_app)

        cat_idx = CATEGORY_IDS.index(analysis.category) if analysis.category in CATEGORY_IDS else 0
        self.combo_category.setCurrentIndex(cat_idx)

        self.combo_exec.clear()
        for cand in analysis.executables:
            self.combo_exec.addItem(cand.display_label, cand.rel_path)
        if analysis.recommended_executable:
            for i in range(self.combo_exec.count()):
                if self.combo_exec.itemData(i) == analysis.recommended_executable:
                    self.combo_exec.setCurrentIndex(i)
                    break

        self.files_filter_edit.clear()
        self._filter_archive_files("")
        self._render_analysis_texts(analysis)

    def _render_analysis_texts(self, analysis: ArchiveAnalysis) -> None:
        self._apply_arch_banner(analysis)

        self.summary_frame.setVisible(True)
        ver_str = f" v{analysis.version}" if analysis.version else ""
        self.summary_title.setText(f"{analysis.app_name}{ver_str}")

        kind_text = tr(f"gui.kind.{analysis.package_kind.value}")
        arches_text = ", ".join(analysis.detected_arches) if analysis.detected_arches else tr("gui.no_elf")
        self.summary_meta.setText(
            tr(
                "gui.summary_meta",
                kind=kind_text,
                arches=arches_text,
                files=analysis.total_files,
                uncompressed=format_bytes(analysis.uncompressed_size),
                compressed=format_bytes(analysis.archive_size),
            )
        )

        self.btn_run_install_sh.setVisible(bool(analysis.install_scripts))
        if analysis.install_scripts:
            self.btn_run_install_sh.setText(
                tr("gui.btn.open_script", script=analysis.install_scripts[0].rel_path)
            )
        self.btn_extract_source.setVisible(analysis.package_kind == PackageKind.SOURCE_CODE)

        self.detail_tabs.setTabText(1, tr("gui.subtab.contents_count", count=len(analysis.file_list)))

        # Script / README
        self._docs_entries.clear()
        self.docs_selector.clear()
        for sc in analysis.install_scripts:
            label = tr("gui.script_label", path=sc.rel_path)
            if sc.uses_sudo:
                label += tr("gui.script_sudo_tag")
            self._docs_entries.append((label, sc.content))
        if analysis.readme_text and analysis.readme_path:
            self._docs_entries.append((tr("gui.readme_label", path=analysis.readme_path), analysis.readme_text))

        if self._docs_entries:
            for label, _ in self._docs_entries:
                self.docs_selector.addItem(label)
            self.docs_selector.setCurrentIndex(0)
            self._on_doc_selected(0)
            self.detail_tabs.setTabText(2, tr("gui.subtab.docs_count", count=len(self._docs_entries)))
        else:
            self.docs_viewer.setPlainText(tr("gui.docs.empty"))
            self.detail_tabs.setTabText(2, tr("gui.subtab.docs"))

        has_exec = self.combo_exec.count() > 0
        if analysis.package_kind == PackageKind.SOURCE_CODE and not has_exec:
            self.btn_install.setEnabled(False)
            self.btn_install.setText(tr("gui.btn.install"))
            self.status_label.setText(tr("gui.status.source"))
        elif analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            self.btn_install.setEnabled(has_exec)
            self.btn_install.setText(tr("gui.btn.install_anyway"))
            self.status_label.setText(tr("gui.status.incompat"))
        else:
            self.btn_install.setEnabled(has_exec)
            self.btn_install.setText(tr("gui.btn.install"))
            if has_exec:
                self.status_label.setText(
                    tr("gui.status.ready", path=self.paths.apps_dir / analysis.app_slug)
                )
            else:
                self.status_label.setText(tr("gui.status.no_exec"))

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
            msg += tr("gui.banner.script_note", script=analysis.install_scripts[0].rel_path)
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
            self.combo_exec.insertItem(0, tr("gui.exec.manual", rel=rel), rel)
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
                    self.archive_files_list.addItem(tr("gui.files.truncated", limit=limit))
                    break

    def _on_doc_selected(self, idx: int) -> None:
        if 0 <= idx < len(self._docs_entries):
            self.docs_viewer.setPlainText(self._docs_entries[idx][1])

    # --- Installation ---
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
            QMessageBox.warning(self, APP_NAME, tr("gui.dlg.enter_name"))
            return
        if not exec_rel:
            QMessageBox.warning(self, APP_NAME, tr("gui.dlg.select_exec"))
            return

        allow_incompat = False
        if analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            reply = QMessageBox.warning(
                self,
                tr("gui.dlg.incompat_title"),
                tr("gui.dlg.incompat_body", msg=analysis.arch_message),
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
                tr("gui.dlg.exists_title"),
                tr("gui.dlg.exists_body", name=existing.app_name, app_id=app_id),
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
        self.status_label.setText(tr("gui.status.installing"))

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
        self.status_label.setText(tr("gui.status.install_failed"))
        QMessageBox.critical(self, tr("gui.dlg.install_failed_title"), err)

    def _on_install_finished(self, result: InstallResult) -> None:
        self.btn_install.setEnabled(True)
        self.btn_browse.setEnabled(True)
        self.btn_open_header.setEnabled(True)
        self.progress_bar.setValue(100)
        self._refresh_installed_apps()

        app = result.installed_app
        self.status_label.setText(tr("gui.status.install_ok", name=app.app_name))

        lines = [
            tr("gui.dlg.install_ok_header", name=app.app_name),
            tr("gui.dlg.install_ok_dir", path=app.install_dir),
            tr("gui.dlg.install_ok_exec", path=app.executable_path),
        ]
        if app.bin_symlink:
            lines.append(tr("gui.dlg.install_ok_bin", cmd=Path(app.bin_symlink).name))
        if app.desktop_file:
            lines.append(tr("gui.dlg.install_ok_menu"))
        if app.desktop_shortcut:
            lines.append(tr("gui.dlg.install_ok_desktop", path=app.desktop_shortcut))

        if result.missing_libraries:
            libs_html = "<br>".join(f"• <code>{lib}</code>" for lib in result.missing_libraries)
            hint_cmd = detect_distro_lib_search_hint().replace("<", "&lt;").replace(">", "&gt;")
            lines.append(tr("gui.dlg.install_ok_missing_libs", libs=libs_html, hint=hint_cmd))
        if result.warnings:
            warn_html = "<br>".join(f"• {w}" for w in result.warnings)
            lines.append(tr("gui.dlg.install_ok_warnings", warnings=warn_html))

        box = QMessageBox(self)
        box.setWindowTitle(tr("gui.dlg.install_ok_title"))
        box.setIcon(QMessageBox.Icon.Information)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText("<br>".join(lines))
        btn_launch = box.addButton(tr("gui.btn.launch_now"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()

        if box.clickedButton() == btn_launch:
            try:
                launch_installed_app(app)
            except Exception as exc:
                QMessageBox.warning(
                    self, APP_NAME, tr("gui.dlg.launch_err", name=app.app_name, error=exc)
                )

    # --- Secondary actions (install.sh / sources) ---
    def _open_bundled_install_script(self) -> None:
        if not self.current_analysis or not self.current_analysis.install_scripts:
            return
        analysis = self.current_analysis
        if analysis.arch_compatibility == ArchCompatibility.INCOMPATIBLE:
            reply = QMessageBox.warning(
                self,
                tr("gui.dlg.incompat_title"),
                tr("gui.dlg.script_incompat_body", msg=analysis.arch_message),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        script = analysis.install_scripts[0]
        try:
            staged = stage_archive(analysis.archive_path, analysis, paths=self.paths)
            launch_install_script_in_terminal(staged, script.rel_path, script.has_install_flag)
            self.status_label.setText(tr("gui.status.staged_konsole", path=staged))
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, tr("gui.dlg.extract_err", error=exc))

    def _extract_source_dialog(self) -> None:
        if not self.current_analysis:
            return
        target = QFileDialog.getExistingDirectory(
            self,
            tr("gui.dlg.pick_source_dest"),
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
                tr("gui.dlg.sources_ok_title"),
                tr("gui.dlg.sources_ok_body", path=staged),
            )
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, tr("gui.dlg.sources_err", error=exc))

    # --- Installed Apps management ---
    def _refresh_installed_apps(self) -> None:
        selected_id = None
        sel_items = self.installed_tree.selectedItems()
        if sel_items:
            selected_id = sel_items[0].data(0, Qt.ItemDataRole.UserRole)

        apps = self.registry.load_all()
        self.main_tabs.setTabText(1, tr("gui.tab.installed_count", count=len(apps)))

        q = self.installed_search.text().strip().lower()
        self.installed_tree.clear()
        to_select: QTreeWidgetItem | None = None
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
            if selected_id and app.app_id == selected_id:
                to_select = item

        if to_select is not None:
            self.installed_tree.setCurrentItem(to_select)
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
            tr("gui.detail.id", val=app.app_id),
            tr("gui.detail.dir", val=app.install_dir),
            tr("gui.detail.exec", val=app.executable_path),
            tr("gui.detail.archive", val=app.source_archive),
        ]
        if app.bin_symlink:
            details.append(tr("gui.detail.bin", val=app.bin_symlink))
        if app.desktop_file:
            details.append(tr("gui.detail.desktop", val=app.desktop_file))
        if app.desktop_shortcut:
            details.append(tr("gui.detail.shortcut", val=app.desktop_shortcut))
        self.installed_detail.setPlainText("\n".join(details))

    def _launch_selected_app(self) -> None:
        app = self._get_selected_installed_app()
        if not app:
            return
        try:
            launch_installed_app(app)
        except Exception as exc:
            QMessageBox.critical(
                self, APP_NAME, tr("gui.dlg.launch_err", name=app.app_name, error=exc)
            )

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
            tr("gui.dlg.uninstall_title"),
            tr("gui.dlg.uninstall_body", name=app.app_name, dir=app.install_dir),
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
                tr("gui.dlg.uninstall_ok_title"),
                tr("gui.dlg.uninstall_ok_body", name=app.app_name),
            )
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, tr("gui.dlg.uninstall_err", error=exc))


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
