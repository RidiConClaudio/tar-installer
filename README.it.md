# TarInstaller

*[English](README.md) | Italiano*

[![Cross-Distro CI](https://github.com/RidiConClaudio/tar-installer/actions/workflows/ci.yml/badge.svg)](https://github.com/RidiConClaudio/tar-installer/actions/workflows/ci.yml)

Installer grafico (**PyQt6**) e da terminale per archivi `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2`, `.tar.zst` e `.tar` su Linux, con controllo automatico dell'**architettura CPU (ELF)** e integrazione nei menu contestuali dei principali ambienti desktop.

## Screenshot

### Installazione di un archivio compatibile (`x86_64`)
![Schermata principale di TarInstaller con archivio compatibile](assets/screenshots/install-compatible.png)

### Rilevamento automatico di architettura incompatibile (`ARM64` su `x86_64`) e script `install.sh`
![Avviso architettura incompatibile e rilevamento install.sh](assets/screenshots/install-arch-warning.png)

### Gestione e disinstallazione delle app installate
![Scheda App installate con avvio, cartella e disinstallazione](assets/screenshots/installed-apps.png)

## Installazione

### 1. Comando unico (Consigliato — Funziona su tutte le distro Linux)

Non richiede `git`. Usa il `PyQt6` di sistema se presente, oppure configura automaticamente un ambiente virtuale isolato:

```bash
curl -fsSL https://raw.githubusercontent.com/RidiConClaudio/tar-installer/main/install.sh | bash
```

### 2. Debian / Ubuntu / Linux Mint / Pop!_OS (Pacchetto `.deb`)

Scarica `tar-installer_*_all.deb` dalla pagina [GitHub Releases](https://github.com/RidiConClaudio/tar-installer/releases) e fai doppio clic (oppure da terminale):

```bash
sudo apt install ./tar-installer_*_all.deb
```

### 3. Con `pipx` o `uv`

```bash
pipx install git+https://github.com/RidiConClaudio/tar-installer.git
tar-installer --setup-desktop
```

### 4. Arch Linux / CachyOS / Manjaro (`PKGBUILD`) o da sorgenti

```bash
git clone https://github.com/RidiConClaudio/tar-installer.git
cd tar-installer
bash setup.sh        # oppure: cd packaging && makepkg -si
```

## Compatibilità Distro & Desktop

Verificato automaticamente in CI su **Ubuntu (Python 3.10, 3.12, 3.13)**, **Fedora** e **Arch Linux / CachyOS**:

| Desktop / File Manager | Integrazione |
| :--- | :--- |
| **KDE Plasma 5 & 6 (Dolphin)** | Tasto destro → *Installa archivio con TarInstaller* + Menu applicazioni |
| **Cinnamon / Linux Mint (Nemo)** | Tasto destro → *Installa archivio con TarInstaller* + Menu applicazioni |
| **GNOME / Ubuntu / Fedora (Nautilus)** | Tasto destro → *Script → Install with TarInstaller* + *Apri con* + Menu app |
| **MATE (Caja)** | Tasto destro → *Script → Install with TarInstaller* + *Apri con* + Menu app |
| **XFCE (Thunar) e altri DE** | Tasto destro → *Apri con → TarInstaller* + Menu applicazioni |

## Funzionalità principali

- **Controllo automatico architettura CPU**: analizza gli header ELF dei binari dentro l'archivio in un unico passaggio streaming (senza estrarlo) e segnala immediatamente incompatibilità (es. archivi `ARM64 / aarch64` su PC `x86_64`).
- **Rilevamento intelligente**: individua nome, versione, eseguibile principale, file `.desktop`, icone (SVG/PNG), eventuali script `install.sh`, `README` e archivi di codice sorgente.
- **Installazione pulita, isolata e sicura**: estrae in `~/.local/share/tar-installer/apps/<id>/` con protezione contro path traversal (`../`), symlink escape e bit setuid/setgid; crea la voce nel menu applicazioni, il comando in `~/.local/bin` e (opzionalmente) il collegamento sulla Scrivania.
- **Controllo dipendenze `ldd`**: segnala eventuali librerie condivise `.so` mancanti indicando il comando giusto per la propria distro (`pacman`, `apt-file`, `dnf`, `zypper`).
- **Disinstallazione completa**: la scheda **App installate** permette di avviare l'app, aprire la cartella o rimuovere ogni singolo file creato con un clic.
- **Supporto `.tar.zst` universale**: funziona su Python 3.10+ (nativo su Python 3.14+, fallback automatico via `zstandard` / `zstd` sulle versioni precedenti).
- **Interfaccia bilingue (EN / IT)**: inglese predefinito con rilevamento automatico della lingua di sistema, selettore live `EN / IT` nella GUI e opzione `--lang` da terminale.

## Uso rapido

- **Dal file manager**: clic destro su un archivio `.tar.gz` / `.tar.*` → **Installa archivio con TarInstaller** (oppure **Apri con → TarInstaller**).
- **Dal menu applicazioni**: apri **TarInstaller** e trascina un archivio nella finestra.
- **Da terminale**:
  ```bash
  tar-installer                           # apre la GUI
  tar-installer /percorso/app.tar.gz      # apre la GUI con l'archivio già analizzato
  tar-installer --inspect app.tar.gz      # analizza l'archivio da CLI
  tar-installer --install app.tar.gz      # installa da CLI
  tar-installer --list                    # elenca le app installate
  tar-installer --uninstall <app-id>      # disinstalla completamente un'app
  tar-installer --setup-desktop           # registra voci menu e file manager
  tar-installer --lang it                 # forza la lingua (en o it)
  ```

## Requisiti

- Linux con **Python 3.10+**
- **PyQt6** (gestito automaticamente dal `.deb`, `pipx` o venv di `setup.sh`; oppure via pacchetto di sistema: `python-pyqt6` su Arch, `python3-pyqt6 python3-pyqt6.qtsvg` su Debian/Ubuntu, `python3-pyqt6` su Fedora, `python3-qt6` su openSUSE)
- `zstd` (opzionale, per archivi `.tar.zst` su Python < 3.14)

## Test

```bash
python3 -m unittest discover -s tests -v
```

## Rimozione di TarInstaller

```bash
curl -fsSL https://raw.githubusercontent.com/RidiConClaudio/tar-installer/main/uninstall-self.sh | bash
```
*(oppure `sudo apt remove tar-installer` se installato tramite `.deb`)*

## Licenza

Distribuito sotto licenza [MIT](LICENSE).
