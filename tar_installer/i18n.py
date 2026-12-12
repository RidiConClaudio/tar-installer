"""Internationalization (i18n) helpers for TarInstaller (English default + Italian)."""

from __future__ import annotations

import locale
import os

SUPPORTED_LANGUAGES = ("en", "it")

_current_lang: str | None = None

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Architecture names
        "arch.x86_64": "x86_64 (Intel/AMD 64-bit)",
        "arch.x86": "x86 (32-bit)",
        "arch.aarch64": "ARM64 (aarch64)",
        "arch.arm": "ARM 32-bit",
        "arch.riscv64": "RISC-V 64-bit",
        "arch.riscv32": "RISC-V 32-bit",
        "arch.ppc64le": "PowerPC 64-bit LE",
        "arch.ppc64": "PowerPC 64-bit",
        # Analyzer messages
        "arch.source": "Source code archive (no precompiled binaries).",
        "arch.script": "Architecture-independent (executable scripts, compatible with {host_arch}).",
        "arch.unknown": "No ELF binary detected in the archive.",
        "arch.compatible": "Compatible with this system ({host_arch_name}).",
        "arch.compatible_32bit": "32-bit (x86) binary on x86_64: usually runnable if 32-bit multilib libraries (lib32) are installed.",
        "arch.incompatible": (
            "INCOMPATIBLE ARCHITECTURE: this archive contains binaries for {arches}, "
            "but this PC runs {host_arch_name}. "
            "The application will not run — please download the {host_arch} (amd64) build instead."
        ),
        "err.archive_not_found": "Archive not found: {path}",
        "err.archive_unreadable": "Unable to read archive '{name}': {error}",
        "warn.special_file": "Skipped unsupported special file: {path}",
        "warn.unsafe_paths": "Detected {count} unsafe paths in the archive (they will be skipped during extraction).",
        "warn.source_code": "Archive detected as source code: it must be compiled before use (detected files: {files}).",
        "warn.no_exec": "No executable file was automatically detected in this archive.",
        "default.app_name": "Application",
        # Installer messages
        "warn.unsafe_blocked": "Blocked unsafe path: {path}",
        "warn.outside_blocked": "Blocked path outside destination: {path}",
        "warn.hardlink_unsafe": "Blocked unsafe hardlink: {rel} -> {link}",
        "warn.symlink_abs": "Skipped absolute symlink for security: {rel} -> {link}",
        "warn.symlink_escape": "Blocked escaping symlink: {rel} -> {link}",
        "warn.hardlink_invalid": "Skipped invalid hardlink: {rel} -> {link}",
        "warn.bin_exists": "Command '{cmd}' already exists in {bin_dir}: skipped symlink to avoid overwriting it.",
        "prog.extracting": "Extracting: {path}",
        "prog.extracted_count": "Extracted {count} files to {dest}",
        "prog.analyzing": "Analyzing archive...",
        "prog.removing_old": "Removing previous version of {name}...",
        "prog.safe_extract": "Safely extracting archive...",
        "prog.icon": "Installing icon...",
        "prog.bin": "Creating command in ~/.local/bin...",
        "prog.desktop": "Creating application menu entry...",
        "prog.ldd": "Checking system libraries (ldd)...",
        "prog.done": "Installation completed!",
        "err.invalid_id": "Invalid application identifier.",
        "err.already_installed": "An app with ID '{app_id}' ({name}) is already installed. Enable overwrite or pick another name.",
        "err.no_exec_selected": "No executable selected for installation.",
        "err.invalid_exec_path": "Invalid executable path: {path}",
        "err.exec_not_found_after": "Selected executable '{path}' was not found after extraction.",
        "err.app_not_registered": "Application '{app_id}' not found in registry.",
        "err.exec_not_found": "Executable not found: {path}",
        "desktop.default_comment": "Installed from {archive}",
        "konsole.header": "=== TarInstaller: archive extracted to {dir} ===",
        "konsole.script": "Detected script: {script}",
        "konsole.suggested": "Suggested command: {cmd}",
        "konsole.hint": "Review the script before running it (e.g.: less {quoted}).",
        # Categories
        "cat.Utility": "Utility / Accessories",
        "cat.Network": "Internet & Network",
        "cat.Graphics": "Graphics",
        "cat.AudioVideo": "Audio & Video",
        "cat.Development": "Development",
        "cat.Game": "Games",
        "cat.Office": "Office",
        "cat.System": "System",
        "cat.Education": "Education",
        "cat.Science": "Science",
        # GUI
        "gui.filter": "Tar Archives (*.tar.gz *.tgz *.tar.xz *.txz *.tar.bz2 *.tbz2 *.tbz *.tar.zst *.tzst *.tar);;All files (*)",
        "gui.subtitle": "Installer & manager for .tar.gz / .tar.* archives  •  System: {host_arch}",
        "gui.btn.open_archive": "Open Archive...",
        "gui.tab.install": "Install Archive",
        "gui.tab.installed": "Installed Apps",
        "gui.tab.installed_count": "Installed Apps ({count})",
        "gui.drop_hint": "Drag and drop a .tar.gz / .tar.xz / .tar.bz2 / .tar.zst file here, or click \"Browse...\"",
        "gui.btn.browse": "Browse...",
        "gui.btn.open_script": "Open {script} in Konsole",
        "gui.tip.open_script": "Extracts the archive and opens a terminal so you can inspect or run the bundled install script.",
        "gui.btn.extract_source": "Extract Sources...",
        "gui.subtab.config": "Configuration",
        "gui.subtab.contents": "Archive Contents",
        "gui.subtab.contents_count": "Contents ({count} files)",
        "gui.subtab.docs": "Script / README",
        "gui.subtab.docs_count": "Script / README ({count})",
        "gui.label.app_name": "Application name:",
        "gui.label.app_id": "Install ID:",
        "gui.label.exec": "Main executable:",
        "gui.btn.other_file": "Other file...",
        "gui.label.category": "Menu category:",
        "gui.label.comment": "Description:",
        "gui.placeholder.comment": "Short description (optional)",
        "gui.chk.menu": "Add to desktop application menu",
        "gui.chk.bin": "Create terminal command in ~/.local/bin:",
        "gui.chk.desktop": "Create Desktop shortcut",
        "gui.chk.terminal": "Run in terminal (for CLI apps without a GUI)",
        "gui.placeholder.filter_files": "Filter files in archive...",
        "gui.docs.empty": "No install.sh script or README file found in this archive.",
        "gui.status.select": "Select a .tar.gz archive to get started.",
        "gui.btn.install": "Install Application",
        "gui.btn.install_anyway": "Install Anyway (Not Recommended)",
        "gui.placeholder.search_installed": "Search installed apps...",
        "gui.btn.refresh": "Refresh",
        "gui.col.app": "Application",
        "gui.col.version": "Version",
        "gui.col.arch": "Architecture",
        "gui.col.size": "Size",
        "gui.col.date": "Installed on",
        "gui.placeholder.detail": "Select an application to view details and installed paths.",
        "gui.btn.launch": "Launch",
        "gui.btn.open_dir": "Open Folder",
        "gui.btn.uninstall": "Uninstall",
        "gui.dlg.pick_exec_title": "Choose executable inside archive",
        "gui.dlg.close_busy": "Please wait for the ongoing installation to finish before closing.",
        "gui.dlg.browse_title": "Select .tar.gz / .tar.* archive",
        "gui.dlg.file_not_found": "File not found:\n{path}",
        "gui.archive_prefix": "Archive: {path}",
        "gui.status.analyzing": "Analyzing {name}...",
        "gui.status.analysis_err": "Error while analyzing archive.",
        "gui.dlg.analysis_err_title": "Archive Analysis Error",
        "gui.kind.binary_app": "Binary application",
        "gui.kind.script_app": "Script application",
        "gui.kind.source_code": "Source code (needs compilation)",
        "gui.kind.archive_other": "Generic archive",
        "gui.no_elf": "no ELF binary",
        "gui.summary_meta": "{kind}  •  Archive arch: {arches}  •  {files} files ({uncompressed} extracted, {compressed} compressed)",
        "gui.script_label": "Script: {path}",
        "gui.script_sudo_tag": " (uses sudo/root)",
        "gui.readme_label": "README: {path}",
        "gui.banner.script_note": "\nℹ This archive also includes '{script}': TarInstaller's standard install isolates the app in your home folder without touching system files.",
        "gui.status.source": "Source code archive detected: use \"Extract Sources...\" to unpack and compile it.",
        "gui.status.incompat": "Warning: architecture is incompatible with this PC!",
        "gui.status.ready": "Ready to install into {path}",
        "gui.status.no_exec": "No executable detected automatically: choose a file via \"Other file...\".",
        "gui.exec.manual": "{rel} [manually selected]",
        "gui.files.truncated": "... (showing first {limit} matching files)",
        "gui.dlg.enter_name": "Please enter an application name.",
        "gui.dlg.select_exec": "Please select an executable before installing.",
        "gui.dlg.incompat_title": "Incompatible Architecture!",
        "gui.dlg.incompat_body": "{msg}\n\nDo you really want to install this archive anyway? The program will almost certainly fail to run on this PC.",
        "gui.dlg.exists_title": "Application Already Installed",
        "gui.dlg.exists_body": "An installation of \"{name}\" (ID: {app_id}) already exists.\nDo you want to replace it (upgrade)?",
        "gui.status.installing": "Installing...",
        "gui.status.install_failed": "Installation failed.",
        "gui.dlg.install_failed_title": "Installation Error",
        "gui.status.install_ok": "{name} installed successfully!",
        "gui.dlg.install_ok_title": "Installation Complete",
        "gui.dlg.install_ok_header": "<b>{name}</b> was installed successfully!",
        "gui.dlg.install_ok_dir": "<br><b>Folder:</b> <code>{path}</code>",
        "gui.dlg.install_ok_exec": "<b>Executable:</b> <code>{path}</code>",
        "gui.dlg.install_ok_bin": "<b>Terminal command:</b> <code>{cmd}</code>",
        "gui.dlg.install_ok_menu": "<b>Application menu:</b> entry added.",
        "gui.dlg.install_ok_desktop": "<b>Desktop shortcut:</b> <code>{path}</code>",
        "gui.dlg.install_ok_missing_libs": (
            "<br><span style='color:#d97706'><b>Warning — missing system libraries (ldd):</b></span><br>"
            "{libs}<br>"
            "<i>On Arch/CachyOS you can search packages with: <code>pacman -F &lt;library_name&gt;</code></i>"
        ),
        "gui.dlg.install_ok_warnings": "<br><b>Warnings:</b><br>{warnings}",
        "gui.btn.launch_now": "Launch Now",
        "gui.dlg.launch_err": "Unable to launch {name}:\n{error}",
        "gui.dlg.script_incompat_body": "{msg}\n\nDo you really want to extract this archive and open Konsole for its install script?",
        "gui.status.staged_konsole": "Archive extracted to {path} and opened in Konsole.",
        "gui.dlg.extract_err": "Error during extraction:\n{error}",
        "gui.dlg.pick_source_dest": "Choose destination folder for source files",
        "gui.dlg.sources_ok_title": "Sources Extracted",
        "gui.dlg.sources_ok_body": "Source files have been extracted to:\n{path}",
        "gui.dlg.sources_err": "Error extracting sources:\n{error}",
        "gui.detail.id": "ID: {val}",
        "gui.detail.dir": "Folder: {val}",
        "gui.detail.exec": "Executable: {val}",
        "gui.detail.archive": "Source archive: {val}",
        "gui.detail.bin": "Terminal command: {val}",
        "gui.detail.desktop": "Menu entry: {val}",
        "gui.detail.shortcut": "Desktop shortcut: {val}",
        "gui.dlg.uninstall_title": "Confirm Uninstall",
        "gui.dlg.uninstall_body": (
            "Do you want to completely uninstall \"{name}\"?\n\n"
            "This will remove:\n"
            "• Folder: {dir}\n"
            "• Menu entry, icons, and links created by TarInstaller"
        ),
        "gui.dlg.uninstall_ok_title": "Uninstall Complete",
        "gui.dlg.uninstall_ok_body": "\"{name}\" has been completely removed.",
        "gui.dlg.uninstall_err": "Error while uninstalling:\n{error}",
        # CLI
        "cli.desc": "Graphical (PyQt6) and CLI installer for .tar.gz / .tar.* archives on Linux.",
        "cli.help.archive": "Path to a .tar.gz / .tar.* archive to open in the GUI.",
        "cli.help.inspect": "Inspect an archive from the terminal without opening the GUI.",
        "cli.help.install": "Install an archive directly from the terminal.",
        "cli.help.name": "Custom application name (with --install).",
        "cli.help.exec": "Relative path to the executable inside the archive (with --install).",
        "cli.help.overwrite": "Overwrite an existing installation with the same ID (with --install).",
        "cli.help.force_arch": "Force installation even if CPU architecture is incompatible.",
        "cli.help.no_menu": "Do not create a desktop menu entry.",
        "cli.help.no_bin": "Do not create a command symlink in ~/.local/bin.",
        "cli.help.list": "List applications installed by TarInstaller.",
        "cli.help.uninstall": "Completely uninstall an application by ID.",
        "cli.help.lang": "Interface language (en or it; auto-detected by default).",
        "cli.inspect.archive": "Archive:       {name} ({size})",
        "cli.inspect.app": "Detected app:  {name}{ver}",
        "cli.inspect.kind": "Type:          {kind}",
        "cli.inspect.host": "Host system:   {host}",
        "cli.inspect.elf": "Archive ELF:   {arches}",
        "cli.inspect.compat": "Compatibility: {compat} — {msg}",
        "cli.inspect.files": "Total files:   {count} ({size} extracted)",
        "cli.inspect.exec": "Executable:    {exec}",
        "cli.inspect.candidates": "Executable candidates:",
        "cli.inspect.scripts": "Detected install scripts:",
        "cli.inspect.warnings": "Warnings:",
        "cli.inspect.none": "none",
        "cli.err.no_exec": "Error: no executable detected. Specify --exec <relative_path>.",
        "cli.installed.ok": "\nInstalled:  {name} (ID: {app_id})",
        "cli.installed.dir": "Folder:     {path}",
        "cli.installed.exec": "Executable: {path}",
        "cli.installed.bin": "Command:    {path}",
        "cli.installed.menu": "Menu entry: {path}",
        "cli.installed.missing_libs": "Missing libraries (ldd):",
        "cli.installed.warning": "Warning: {msg}",
        "cli.list.empty": "No applications installed via TarInstaller.",
        "cli.uninstalled": "Completely uninstalled: {name} ({app_id})",
        "cli.error": "Error: {error}",
    },
    "it": {
        # Architecture names
        "arch.x86_64": "x86_64 (Intel/AMD 64-bit)",
        "arch.x86": "x86 (32-bit)",
        "arch.aarch64": "ARM64 (aarch64)",
        "arch.arm": "ARM 32-bit",
        "arch.riscv64": "RISC-V 64-bit",
        "arch.riscv32": "RISC-V 32-bit",
        "arch.ppc64le": "PowerPC 64-bit LE",
        "arch.ppc64": "PowerPC 64-bit",
        # Analyzer messages
        "arch.source": "Archivio di codice sorgente (nessun binario precompilato).",
        "arch.script": "Indipendente dall'architettura (script eseguibili, compatibile con {host_arch}).",
        "arch.unknown": "Nessun binario ELF rilevato nell'archivio.",
        "arch.compatible": "Compatibile con questo sistema ({host_arch_name}).",
        "arch.compatible_32bit": "Binario 32-bit (x86) su PC x86_64: eseguibile se sono presenti le librerie multilib (lib32).",
        "arch.incompatible": (
            "ARCHITETTURA INCOMPATIBILE: questo archivio contiene binari per {arches}, "
            "ma questo PC usa {host_arch_name}. "
            "I programmi non si avvieranno: scarica la versione per {host_arch} (amd64)."
        ),
        "err.archive_not_found": "Archivio non trovato: {path}",
        "err.archive_unreadable": "Impossibile leggere l'archivio '{name}': {error}",
        "warn.special_file": "Ignorato file speciale non supportato: {path}",
        "warn.unsafe_paths": "Rilevati {count} percorsi non sicuri nell'archivio (verranno ignorati durante l'estrazione).",
        "warn.source_code": "Archivio identificato come codice sorgente: per usarlo occorre compilarlo (file rilevati: {files}).",
        "warn.no_exec": "Nessun file eseguibile rilevato automaticamente nell'archivio.",
        "default.app_name": "Applicazione",
        # Installer messages
        "warn.unsafe_blocked": "Percorso non sicuro bloccato: {path}",
        "warn.outside_blocked": "Percorso fuori destinazione bloccato: {path}",
        "warn.hardlink_unsafe": "Hardlink non sicuro bloccato: {rel} -> {link}",
        "warn.symlink_abs": "Symlink assoluto ignorato per sicurezza: {rel} -> {link}",
        "warn.symlink_escape": "Symlink fuori destinazione bloccato: {rel} -> {link}",
        "warn.hardlink_invalid": "Hardlink non valido ignorato: {rel} -> {link}",
        "warn.bin_exists": "Comando '{cmd}' già esistente in {bin_dir}: symlink saltato per evitare sovrascritture.",
        "prog.extracting": "Estrazione: {path}",
        "prog.extracted_count": "Estratti {count} file in {dest}",
        "prog.analyzing": "Analisi dell'archivio...",
        "prog.removing_old": "Rimozione versione precedente di {name}...",
        "prog.safe_extract": "Estrazione sicura dell'archivio...",
        "prog.icon": "Installazione icona...",
        "prog.bin": "Creazione comando in ~/.local/bin...",
        "prog.desktop": "Creazione voce nel menu applicazioni...",
        "prog.ldd": "Controllo librerie di sistema (ldd)...",
        "prog.done": "Installazione completata!",
        "err.invalid_id": "Identificativo applicazione non valido.",
        "err.already_installed": "Esiste già un'app installata con ID '{app_id}' ({name}). Abilita la sovrascrittura o scegli un altro nome.",
        "err.no_exec_selected": "Nessun eseguibile selezionato per l'installazione.",
        "err.invalid_exec_path": "Percorso eseguibile non valido: {path}",
        "err.exec_not_found_after": "L'eseguibile selezionato '{path}' non è stato trovato dopo l'estrazione.",
        "err.app_not_registered": "Applicazione '{app_id}' non trovata nel registro.",
        "err.exec_not_found": "Eseguibile non trovato: {path}",
        "desktop.default_comment": "Installato da {archive}",
        "konsole.header": "=== TarInstaller: cartella estratta in {dir} ===",
        "konsole.script": "Script rilevato: {script}",
        "konsole.suggested": "Comando suggerito: {cmd}",
        "konsole.hint": "Controlla lo script prima di eseguirlo (es: less {quoted}).",
        # Categories
        "cat.Utility": "Accessori / Utility",
        "cat.Network": "Internet e Rete",
        "cat.Graphics": "Grafica",
        "cat.AudioVideo": "Audio e Video",
        "cat.Development": "Sviluppo",
        "cat.Game": "Giochi",
        "cat.Office": "Ufficio",
        "cat.System": "Sistema",
        "cat.Education": "Istruzione",
        "cat.Science": "Scienza",
        # GUI
        "gui.filter": "Archivi Tar (*.tar.gz *.tgz *.tar.xz *.txz *.tar.bz2 *.tbz2 *.tbz *.tar.zst *.tzst *.tar);;Tutti i file (*)",
        "gui.subtitle": "Installer e gestore per archivi .tar.gz / .tar.*  •  Sistema: {host_arch}",
        "gui.btn.open_archive": "Apri archivio...",
        "gui.tab.install": "Installa archivio",
        "gui.tab.installed": "App installate",
        "gui.tab.installed_count": "App installate ({count})",
        "gui.drop_hint": "Trascina qui un file .tar.gz / .tar.xz / .tar.bz2 / .tar.zst oppure clicca \"Sfoglia...\"",
        "gui.btn.browse": "Sfoglia...",
        "gui.btn.open_script": "Apri {script} in Konsole",
        "gui.tip.open_script": "Estrae l'archivio e apre il terminale per controllare/avviare lo script di installazione originale.",
        "gui.btn.extract_source": "Estrai sorgenti...",
        "gui.subtab.config": "Configurazione",
        "gui.subtab.contents": "Contenuto archivio",
        "gui.subtab.contents_count": "Contenuto ({count} file)",
        "gui.subtab.docs": "Script / README",
        "gui.subtab.docs_count": "Script / README ({count})",
        "gui.label.app_name": "Nome applicazione:",
        "gui.label.app_id": "ID installazione:",
        "gui.label.exec": "Eseguibile principale:",
        "gui.btn.other_file": "Altro file...",
        "gui.label.category": "Categoria menu:",
        "gui.label.comment": "Descrizione:",
        "gui.placeholder.comment": "Descrizione breve (opzionale)",
        "gui.chk.menu": "Aggiungi al menu applicazioni di KDE",
        "gui.chk.bin": "Crea comando da terminale in ~/.local/bin:",
        "gui.chk.desktop": "Crea collegamento sulla Scrivania",
        "gui.chk.terminal": "Esegui nel terminale (per app CLI / senza interfaccia grafica)",
        "gui.placeholder.filter_files": "Cerca file nell'archivio...",
        "gui.docs.empty": "Nessuno script install.sh o file README trovato nell'archivio.",
        "gui.status.select": "Seleziona un archivio .tar.gz per iniziare.",
        "gui.btn.install": "Installa applicazione",
        "gui.btn.install_anyway": "Installa comunque (sconsigliato)",
        "gui.placeholder.search_installed": "Cerca tra le app installate...",
        "gui.btn.refresh": "Aggiorna",
        "gui.col.app": "Applicazione",
        "gui.col.version": "Versione",
        "gui.col.arch": "Architettura",
        "gui.col.size": "Dimensione",
        "gui.col.date": "Installata il",
        "gui.placeholder.detail": "Seleziona un'applicazione per vedere i dettagli e i percorsi.",
        "gui.btn.launch": "Avvia",
        "gui.btn.open_dir": "Apri cartella",
        "gui.btn.uninstall": "Disinstalla",
        "gui.dlg.pick_exec_title": "Scegli file eseguibile nell'archivio",
        "gui.dlg.close_busy": "Attendi il completamento dell'installazione in corso prima di chiudere.",
        "gui.dlg.browse_title": "Seleziona archivio .tar.gz / .tar.*",
        "gui.dlg.file_not_found": "File non trovato:\n{path}",
        "gui.archive_prefix": "Archivio: {path}",
        "gui.status.analyzing": "Analisi in corso di {name}...",
        "gui.status.analysis_err": "Errore durante l'analisi dell'archivio.",
        "gui.dlg.analysis_err_title": "Errore analisi archivio",
        "gui.kind.binary_app": "Applicazione binaria",
        "gui.kind.script_app": "Applicazione script",
        "gui.kind.source_code": "Codice sorgente (da compilare)",
        "gui.kind.archive_other": "Archivio generico",
        "gui.no_elf": "nessun binario ELF",
        "gui.summary_meta": "{kind}  •  Architettura archivio: {arches}  •  {files} file ({uncompressed} estratti, {compressed} compressi)",
        "gui.script_label": "Script: {path}",
        "gui.script_sudo_tag": " (usa sudo/root)",
        "gui.readme_label": "README: {path}",
        "gui.banner.script_note": "\nℹ Questo archivio include anche '{script}': l'installazione standard di TarInstaller isola l'app nella tua home senza toccare file di sistema.",
        "gui.status.source": "Archivio di codice sorgente rilevato: usa \"Estrai sorgenti...\" per estrarlo e compilarlo.",
        "gui.status.incompat": "Attenzione: architettura incompatibile con questo PC!",
        "gui.status.ready": "Pronto per l'installazione in {path}",
        "gui.status.no_exec": "Nessun eseguibile rilevato automaticamente: scegli un file con \"Altro file...\".",
        "gui.exec.manual": "{rel} [selezionato manualmente]",
        "gui.files.truncated": "... (mostrati i primi {limit} file corrispondenti)",
        "gui.dlg.enter_name": "Inserisci un nome per l'applicazione.",
        "gui.dlg.select_exec": "Seleziona un file eseguibile prima di installare.",
        "gui.dlg.incompat_title": "Architettura incompatibile!",
        "gui.dlg.incompat_body": "{msg}\n\nVuoi davvero installare questo archivio comunque? Il programma quasi certamente non potrà avviarsi su questo PC.",
        "gui.dlg.exists_title": "Applicazione già installata",
        "gui.dlg.exists_body": "Esiste già un'installazione di \"{name}\" (ID: {app_id}).\nVuoi sostituirla (aggiornamento)?",
        "gui.status.installing": "Installazione in corso...",
        "gui.status.install_failed": "Installazione fallita.",
        "gui.dlg.install_failed_title": "Errore durante l'installazione",
        "gui.status.install_ok": "{name} installato con successo!",
        "gui.dlg.install_ok_title": "Installazione completata",
        "gui.dlg.install_ok_header": "<b>{name}</b> è stato installato correttamente!",
        "gui.dlg.install_ok_dir": "<br><b>Cartella:</b> <code>{path}</code>",
        "gui.dlg.install_ok_exec": "<b>Eseguibile:</b> <code>{path}</code>",
        "gui.dlg.install_ok_bin": "<b>Comando terminale:</b> <code>{cmd}</code>",
        "gui.dlg.install_ok_menu": "<b>Menu applicazioni:</b> voce aggiunta.",
        "gui.dlg.install_ok_desktop": "<b>Scrivania:</b> <code>{path}</code>",
        "gui.dlg.install_ok_missing_libs": (
            "<br><span style='color:#d97706'><b>Attenzione — librerie di sistema mancanti (ldd):</b></span><br>"
            "{libs}<br>"
            "<i>Su CachyOS/Arch puoi cercare i pacchetti con: <code>pacman -F &lt;nome_libreria&gt;</code></i>"
        ),
        "gui.dlg.install_ok_warnings": "<br><b>Avvisi:</b><br>{warnings}",
        "gui.btn.launch_now": "Avvia ora",
        "gui.dlg.launch_err": "Impossibile avviare {name}:\n{error}",
        "gui.dlg.script_incompat_body": "{msg}\n\nVuoi davvero estrarre questo archivio e aprire Konsole per lo script di installazione?",
        "gui.status.staged_konsole": "Archivio estratto in {path} e aperto in Konsole.",
        "gui.dlg.extract_err": "Errore durante l'estrazione:\n{error}",
        "gui.dlg.pick_source_dest": "Scegli cartella di destinazione per i sorgenti",
        "gui.dlg.sources_ok_title": "Sorgenti estratti",
        "gui.dlg.sources_ok_body": "I sorgenti sono stati estratti in:\n{path}",
        "gui.dlg.sources_err": "Errore estrazione sorgenti:\n{error}",
        "gui.detail.id": "ID: {val}",
        "gui.detail.dir": "Cartella: {val}",
        "gui.detail.exec": "Eseguibile: {val}",
        "gui.detail.archive": "Archivio di origine: {val}",
        "gui.detail.bin": "Comando terminale: {val}",
        "gui.detail.desktop": "Voce menu: {val}",
        "gui.detail.shortcut": "Collegamento Scrivania: {val}",
        "gui.dlg.uninstall_title": "Conferma disinstallazione",
        "gui.dlg.uninstall_body": (
            "Vuoi disinstallare completamente \"{name}\"?\n\n"
            "Verranno rimossi:\n"
            "• Cartella: {dir}\n"
            "• Voce menu, icone e collegamenti creati da TarInstaller"
        ),
        "gui.dlg.uninstall_ok_title": "Disinstallazione completata",
        "gui.dlg.uninstall_ok_body": "\"{name}\" è stato rimosso completamente.",
        "gui.dlg.uninstall_err": "Errore durante la disinstallazione:\n{error}",
        # CLI
        "cli.desc": "Installer grafico (PyQt6) e CLI per archivi .tar.gz / .tar.* su Linux.",
        "cli.help.archive": "Percorso di un archivio .tar.gz / .tar.* da aprire nella GUI.",
        "cli.help.inspect": "Analizza un archivio da terminale senza aprire la GUI.",
        "cli.help.install": "Installa un archivio direttamente da terminale.",
        "cli.help.name": "Nome applicazione personalizzato (solo con --install).",
        "cli.help.exec": "Percorso relativo dell'eseguibile dentro l'archivio (solo con --install).",
        "cli.help.overwrite": "Sovrascrive un'installazione esistente con lo stesso ID (solo con --install).",
        "cli.help.force_arch": "Forza l'installazione anche se l'architettura CPU è incompatibile.",
        "cli.help.no_menu": "Non creare la voce nel menu applicazioni.",
        "cli.help.no_bin": "Non creare il comando in ~/.local/bin.",
        "cli.help.list": "Elenca le applicazioni installate da TarInstaller.",
        "cli.help.uninstall": "Disinstalla completamente un'applicazione per ID.",
        "cli.help.lang": "Lingua interfaccia (en o it; rilevata automaticamente di default).",
        "cli.inspect.archive": "Archivio:      {name} ({size})",
        "cli.inspect.app": "App rilevata:  {name}{ver}",
        "cli.inspect.kind": "Tipo:          {kind}",
        "cli.inspect.host": "Sistema host:  {host}",
        "cli.inspect.elf": "Archivio ELF:  {arches}",
        "cli.inspect.compat": "Compatibilità: {compat} — {msg}",
        "cli.inspect.files": "File totali:   {count} ({size} estratti)",
        "cli.inspect.exec": "Eseguibile:    {exec}",
        "cli.inspect.candidates": "Candidati eseguibili:",
        "cli.inspect.scripts": "Script di installazione rilevati:",
        "cli.inspect.warnings": "Avvisi:",
        "cli.inspect.none": "nessuno",
        "cli.err.no_exec": "Errore: nessun eseguibile rilevato. Specifica --exec <percorso_relativo>.",
        "cli.installed.ok": "\nInstallato: {name} (ID: {app_id})",
        "cli.installed.dir": "Cartella:   {path}",
        "cli.installed.exec": "Eseguibile: {path}",
        "cli.installed.bin": "Comando:    {path}",
        "cli.installed.menu": "Menu app:   {path}",
        "cli.installed.missing_libs": "Librerie mancanti (ldd):",
        "cli.installed.warning": "Avviso: {msg}",
        "cli.list.empty": "Nessuna applicazione installata tramite TarInstaller.",
        "cli.uninstalled": "Disinstallato completamente: {name} ({app_id})",
        "cli.error": "Errore: {error}",
    },
}


def detect_system_language() -> str:
    """Detect language from env/locale; defaults to English ('en')."""
    for var in ("TAR_INSTALLER_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "").strip().lower()
        if not val or val in ("c", "posix"):
            continue
        code = val.split(".")[0].split("_")[0].split("-")[0]
        if code in SUPPORTED_LANGUAGES:
            return code
        return "en"
    try:
        loc = (locale.getlocale()[0] or "").lower()
        code = loc.split("_")[0]
        if code in SUPPORTED_LANGUAGES:
            return code
    except Exception:
        pass
    return "en"


def get_language() -> str:
    global _current_lang
    if _current_lang is None:
        _current_lang = detect_system_language()
    return _current_lang


def set_language(lang: str | None) -> str:
    global _current_lang
    if lang is None:
        _current_lang = detect_system_language()
        return _current_lang
    normalized = lang.strip().lower().split("_")[0].split("-")[0]
    _current_lang = normalized if normalized in SUPPORTED_LANGUAGES else "en"
    return _current_lang


def tr(key: str, **kwargs) -> str:
    """Translate a key using the active language, falling back to English."""
    lang = get_language()
    table = TRANSLATIONS.get(lang, TRANSLATIONS["en"])
    template = table.get(key, TRANSLATIONS["en"].get(key, key))
    if kwargs:
        try:
            return template.format(**kwargs)
        except KeyError:
            return template
    return template
