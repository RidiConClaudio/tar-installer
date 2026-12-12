# TarInstaller

*[English](README.md) | Italiano*

Installer grafico (**PyQt6**) e da terminale per archivi `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2`, `.tar.zst` e `.tar` su Linux, con integrazione nativa per **KDE Plasma / Dolphin** e controllo automatico dell'**architettura CPU (ELF)**.

## Screenshot

### Installazione di un archivio compatibile (`x86_64`)
![Schermata principale di TarInstaller con archivio compatibile](assets/screenshots/install-compatible.png)

### Rilevamento automatico di architettura incompatibile (`ARM64` su `x86_64`) e script `install.sh`
![Avviso architettura incompatibile e rilevamento install.sh](assets/screenshots/install-arch-warning.png)

### Gestione e disinstallazione delle app installate
![Scheda App installate con avvio, cartella e disinstallazione](assets/screenshots/installed-apps.png)

## Funzionalità principali

- **Controllo automatico architettura CPU**: analizza gli header ELF dei binari dentro l'archivio in un unico passaggio streaming (senza estrarlo) e segnala immediatamente incompatibilità (es. archivi `ARM64 / aarch64` su PC `x86_64`).
- **Rilevamento intelligente**: individua nome, versione, eseguibile principale, file `.desktop`, icone (SVG/PNG), eventuali script `install.sh`, `README` e archivi di codice sorgente.
- **Installazione pulita, isolata e sicura**: estrae in `~/.local/share/tar-installer/apps/<id>/` con protezione contro path traversal (`../`), symlink escape e bit setuid/setgid; crea la voce nel menu applicazioni, il comando in `~/.local/bin` e (opzionalmente) il collegamento sulla Scrivania.
- **Controllo dipendenze `ldd`**: segnala eventuali librerie condivise `.so` mancanti al termine dell'installazione.
- **Disinstallazione completa**: la scheda **App installate** permette di avviare l'app, aprire la cartella o rimuovere ogni singolo file creato con un clic.
- **Integrazione Dolphin (KDE Plasma 6)**: clic destro su qualsiasi `.tar.gz` / `.tar.*` → **Installa archivio con TarInstaller**.
- **Interfaccia bilingue (EN / IT)**: rileva automaticamente la lingua di sistema con selettore live `EN / IT` nella GUI e opzione `--lang` da terminale.

## Requisiti

- Linux con **Python 3.12+** (Python 3.14+ per `.tar.zst` nativo in `tarfile`)
- **PyQt6** (`python-pyqt6` su Arch / CachyOS)
- KDE Plasma / Dolphin (opzionale, per il menu contestuale tasto destro)

## Installazione

```bash
git clone https://github.com/RidiConClaudio/tar-installer.git
cd tar-installer
bash setup.sh
```

## Uso rapido

- **Da Dolphin**: clic destro su un archivio `.tar.gz` → **Installa archivio con TarInstaller**.
- **Dal menu applicazioni**: apri **TarInstaller** e trascina un archivio nella finestra.
- **Da terminale**:
  ```bash
  tar-installer                           # apre la GUI
  tar-installer /percorso/app.tar.gz      # apre la GUI con l'archivio già analizzato
  tar-installer --inspect app.tar.gz      # analizza l'archivio da CLI
  tar-installer --install app.tar.gz      # installa da CLI
  tar-installer --list                    # elenca le app installate
  tar-installer --uninstall <app-id>      # disinstalla completamente un'app
  tar-installer --lang it                 # forza la lingua (en o it)
  ```

## Test

```bash
python3 -m unittest discover -s tests -v
```

## Rimozione di TarInstaller

```bash
bash uninstall-self.sh
```

## Licenza

Distribuito sotto licenza [MIT](LICENSE).
