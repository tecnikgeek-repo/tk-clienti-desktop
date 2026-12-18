"""Percorsi, impostazioni e piccole utilità di sistema (Windows, Mac e Linux)."""
import json
import os
import sys

from tkclienti import APP_TITLE
from tkclienti import tk_linux  # libreria comune dei software TK (su Windows e Mac non fa niente)

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
LINUX_DESKTOP_ID = "tk-clienti"  # nome del file .desktop = app_id della finestra su Wayland (icona nella barra)


def mac_bundle_path():
    """Percorso di «tk-clienti.app» se il programma gira dal bundle macOS."""
    exe = os.path.abspath(sys.executable)
    marker = ".app/Contents/MacOS/"
    i = exe.find(marker)
    return exe[:i + 4] if i >= 0 else None


def is_installed():
    """True se gira dal pacchetto (Windows: cartella «app» con il Python incluso; Mac: bundle .app;
    Linux: file AppImage)."""
    if IS_MAC:
        return bool(getattr(sys, "frozen", False) and mac_bundle_path())
    if IS_LINUX:
        return bool(tk_linux.appimage_path())
    bundled = os.path.join(APP_ROOT, "python")
    return os.path.isfile(os.path.join(bundled, "pythonw.exe")) and \
        os.path.normcase(os.path.abspath(sys.base_prefix)) == os.path.normcase(bundled)


def _writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".prova")
        open(probe, "w").close()
        os.remove(probe)
        return True
    except OSError:
        return False


def _da_store():
    from tkclienti.store import da_store
    return da_store()


def _dati_del_sito():
    """Le cartelle «Dati» dove può stare la versione scaricata dal sito su questo computer."""
    trovate = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\tk-clienti") as k:
            trovate.append(os.path.join(winreg.QueryValueEx(k, "InstallLocation")[0], "Dati"))
    except (ImportError, OSError):
        pass
    locale = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    trovate.append(os.path.join(locale, "Programs", APP_TITLE, "Dati"))
    try:
        # cartella scelta da chi l'ha scaricata: tk-clienti la scrive per tk-note («…\\app\\run.py»)
        from tkclienti import tk_coppia
        with open(os.path.join(tk_coppia.cartella(), APP_TITLE + ".json"), encoding="utf-8") as fh:
            for pezzo in json.load(fh).get("comando") or []:
                if str(pezzo).lower().endswith("run.py"):
                    app = os.path.dirname(os.path.abspath(pezzo))
                    trovate += [os.path.join(os.path.dirname(app), "Dati"), os.path.join(app, "Dati")]
    except (OSError, ValueError, AttributeError):
        pass
    trovate.append(os.path.join(os.path.expanduser("~"), "Documents", APP_TITLE))  # riserva di data_dir()
    return trovate


def _dati_store():
    """Versione del Microsoft Store: la cartella dei dati.
    1. quella già scelta in un avvio di prima (cartella-dati.txt), se c'è ancora;
    2. %LOCALAPPDATA%\\tk-clienti, se ci sono già i dati;
    3. la cartella «Dati» della versione scaricata dal sito: chi passa allo Store ritrova clienti, preventivi,
       impostazioni e collegamento a Google Drive (è lo stesso computer, non un dispositivo nuovo);
    4. altrimenti %LOCALAPPDATA%\\tk-clienti, nuova.
    Il pacchetto non virtualizza le scritture (AppxManifest.xml, unvirtualizedResources): sono cartelle vere, le
    stesse che vedono la versione del sito ed Esplora file, e la disinstallazione non le cancella."""
    propria = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local"),
                           APP_TITLE)
    nota = os.path.join(propria, "cartella-dati.txt")
    db = "tk_clienti.db"  # archivio.NOME_DATABASE

    def buona(c):
        return os.path.isfile(os.path.join(c, db)) and _writable_dir(c)
    try:
        with open(nota, encoding="utf-8") as fh:
            c = fh.read().strip()
        if c and buona(c):
            return c
    except OSError:
        pass
    if os.path.isfile(os.path.join(propria, db)):
        return propria
    for c in _dati_del_sito():
        if buona(c):
            try:
                os.makedirs(propria, exist_ok=True)
                with open(nota, "w", encoding="utf-8") as fh:
                    fh.write(c)
            except OSError:
                pass
            return c
    return propria


_DATI = []


def data_dir():
    """Clienti, listino, preventivi e impostazioni. Windows: «Dati» accanto ad «app» (Microsoft Store: vedi
    _dati_store). Mac: Application Support.
    Linux: ~/.local/share/tk-clienti. Gli aggiornamenti non la toccano. TKCLIENTI_DATA la sostituisce (test)."""
    if os.environ.get("TKCLIENTI_DATA"):
        path = os.environ["TKCLIENTI_DATA"]
    elif IS_WIN and _da_store():
        if not _DATI:
            _DATI.append(_dati_store())
        path = _DATI[0]
    elif IS_MAC:
        path = os.path.join(os.path.expanduser("~"), "Library", "Application Support", APP_TITLE)
    elif IS_LINUX:
        path = tk_linux.cartella_dati(APP_TITLE)
    else:
        base = os.path.dirname(APP_ROOT) if is_installed() else APP_ROOT
        path = os.path.join(base, "Dati")
    if not _writable_dir(path):
        path = os.path.join(os.path.expanduser("~"), "Documents", APP_TITLE)
        os.makedirs(path, exist_ok=True)
    return path


def log_dir():
    return data_dir()


def cartella_licenze():
    """Cartella «licenze» del pacchetto: Windows accanto a run.py (cartella «app»), Mac in
    Contents/Resources/licenze, Linux dentro l'AppImage (_internal/licenze); da sorgente quella del repo."""
    candidati = [os.path.join(APP_ROOT, "licenze")]
    if getattr(sys, "_MEIPASS", None):
        candidati.append(os.path.join(sys._MEIPASS, "licenze"))
    bundle = mac_bundle_path()
    if bundle:
        candidati.append(os.path.join(bundle, "Contents", "Resources", "licenze"))
    for c in candidati:
        if os.path.isdir(c):
            return c
    return candidati[0]


def cartella_documenti_utente():
    """Dove proporre il salvataggio delle copie di sicurezza."""
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    if IS_LINUX:
        docs = tk_linux.cartella_utente("DOCUMENTS") or docs  # «Documenti» nella lingua dell'utente
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


def apri_percorso(path):
    """Apre un file o una cartella con il programma del sistema. Falso se non riesce."""
    import subprocess
    try:
        if IS_WIN:
            os.startfile(path)
        elif IS_MAC:
            subprocess.Popen(["open", path])
        else:
            tk_linux.apri(path)  # xdg-open con l'ambiente pulito (senza le librerie del pacchetto)
        return True
    except Exception:
        return False


def install_linux_menu():
    """Linux: voce «tk-clienti» nel menu delle applicazioni con l'icona (si corregge da sola se l'AppImage
    viene spostato, sparisce se viene cancellato)."""
    from tkclienti.lingua import T  # qui e non in cima: lingua.py legge le impostazioni da questo modulo
    icon = os.path.join(getattr(sys, "_MEIPASS", APP_ROOT), "assets", "tk-clienti-512.png")
    return tk_linux.installa_menu(LINUX_DESKTOP_ID, APP_TITLE,
                                  T("Clienti, listino e preventivi in PDF (TecnikGeek)"), "Office;Utility;", icon,
                                  nome_generico=T("Clienti e preventivi"),
                                  parole="clienti;preventivi;listino;magazzino;pdf;excel;commissioni;")


class Settings:
    """Impostazioni in un file JSON nella cartella dei dati."""

    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "impostazioni.json")
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                self.data = json.load(fh)
        except Exception:
            self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value):
        self.data[key] = value
        tmp = self.path + ".nuovo"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass


def create_desktop_shortcut():
    """Icona «tk-clienti» sul Desktop. Niente PowerShell: con il Controllo intelligente delle app non potrebbe
    creare collegamenti (IShellLink dal processo Python, vedi collegamenti.py)."""
    if not IS_WIN:
        raise RuntimeError("disponibile solo su Windows")
    import ctypes
    from tkclienti import collegamenti
    from tkclienti.lingua import T
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)  # Desktop dell'utente
    exe = os.path.join(APP_ROOT, "python", "pythonw.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    lnk = os.path.join(buf.value, APP_TITLE + ".lnk")
    collegamenti.scrivi(lnk, exe, f'"{os.path.join(APP_ROOT, "run.py")}"', APP_ROOT,
                        T("Clienti, listino e preventivi in PDF"), os.path.join(APP_ROOT, "assets", "tk-clienti.ico"))
    return lnk
