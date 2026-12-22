"""tk-clienti per computer (Windows, Mac, Linux): finestra principale, file collegati sincronizzati con l'app per
telefono, coppia con tk-note, aggiornamenti e avvio."""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import os
import sys
import threading
import time
import traceback

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QProgressBar,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from tkclienti import (ACCENTO, ACCENTO_SCURO, APP_TITLE, URL_SORGENTE, VERSION, cartella_drive, coppia, pro, updater,
                       vault)
from tkclienti.archivio import CLIENTI, LISTINO, NOME_DATABASE, PREVENTIVI, Archivio, apri_database
from tkclienti.formati import data_ora
from tkclienti.grafica import GRIGIO_500, TkDialog, avviso, etichetta, ic, mini, ombra, pulsante, stile_completo
from tkclienti.icona_app import render_icon
from tkclienti.impostazioni import Impostazioni
from tkclienti.pagine_altro import PaginaAndamento, PaginaImpostazioni
from tkclienti.pagine_clienti import PaginaCliente, PaginaClienti, PaginaHome, PaginaModificaCliente
from tkclienti.pagine_magazzino import PaginaArticolo, PaginaMagazzino
from tkclienti.pagine_preventivi import PaginaModuloPreventivo, PaginaPreventivi, PaginaPreventivo
from tkclienti.sincro import AccessoGoogle, Drive, ErroreRete, Frase, SincroClienti
from tkclienti.sincronia import Sincronia
from tkclienti.util import APP_ROOT, IS_LINUX, IS_WIN, Settings, cartella_licenze, create_desktop_shortcut, data_dir, \
    is_installed, log_dir
from tkclienti.lingua import LINGUA, QT, T, decimale
from tkclienti.store import da_store
from tkclienti import tk_icona_store

BENVENUTO_RIGHE = (
    T("<b>Sul computer</b> restano clienti, listino e preventivi, nella cartella dei dati di tk-clienti."),
    T("<b>Con il telefono</b> (solo se li colleghi dalle Impostazioni) gli stessi dati stanno in tre file nella "
    "cartella di Dropbox, Google Drive o OneDrive del computer: tk-clienti legge e scrive solo quei file."),
    T("<b>In rete:</b> pietrodefilippis.it per aggiornamenti e statistiche (solo col sì qui sotto)."),
)


if da_store():  # dallo Store gli aggiornamenti li fa Windows
    BENVENUTO_RIGHE = BENVENUTO_RIGHE[:2] + (
        T("<b>In rete:</b> pietrodefilippis.it solo per le statistiche, e solo col sì qui sotto."),)

TUTTO_OK = T("Tutto OK")


def scrivi_log(testo):
    try:
        with open(os.path.join(log_dir(), "tk-clienti.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {testo}\n")
    except OSError:
        pass


def dimensione(n):
    for u in ("byte", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "byte" else decimale(f"{n:.1f}") + f" {u}"
        n /= 1024


# ───────────────────────── lavori in sottofondo ─────────────────────────

class Worker(QThread):
    """Esegue fn() in un thread: done(risultato) oppure failed(eccezione)."""
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(exc)


class DownloadThread(QThread):
    progress = Signal(float, float)
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, url, dest, sha256, parent=None):
        super().__init__(parent)
        self.url, self.dest, self.sha256 = url, dest, sha256
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            updater.download(self.url, self.dest, self.sha256,
                             lambda d, t: self.progress.emit(float(d), float(t)), lambda: self._cancel)
            self.ok.emit(self.dest)
        except InterruptedError:
            self.failed.emit("")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class Attesa(TkDialog):
    """Finestra «sto lavorando» con barra che scorre ed eventuale Annulla."""
    annullato = Signal()

    def __init__(self, parent, titolo, sotto, annullabile=False):
        super().__init__(parent, 420)
        self.testa(render_icon(52), titolo, sotto)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(8)
        self.barra.setRange(0, 0)
        self.barra.setStyleSheet(f"QProgressBar {{ background:#1e293b; border:0; border-radius:4px; }}"
                                 f" QProgressBar::chunk {{ background:{ACCENTO}; border-radius:4px; }}")
        self.corpo.addWidget(self.barra)
        self.stato = QLabel("")
        self.stato.setObjectName("asotto")
        self.corpo.addWidget(self.stato)
        if annullabile:
            self.pulsanti([(T("Annulla"), "ghost", lambda: (self.annullato.emit(), self.reject()))])

    def avanzamento(self, fatto, totale, testo=""):
        if totale > 0:
            self.barra.setRange(0, 1000)
            self.barra.setValue(int(fatto * 1000 / totale))
        self.stato.setText(testo)

    def keyPressEvent(self, e):
        if e.key() != Qt.Key.Key_Escape:
            super().keyPressEvent(e)


class FinestraAggiornamento(TkDialog):
    def __init__(self, parent, manifest):
        super().__init__(parent, 460)
        self.scelta = "dopo"
        self.testa(render_icon(56), T("È disponibile {0} {1}", APP_TITLE, manifest['version']),
                   T("Stai usando la versione {0}", VERSION) +
                   (T(" · pubblicata il {0}", manifest['date']) if manifest.get("date") else ""))
        note = manifest.get("notes") or []
        if isinstance(note, str):
            note = [note]
        if note:
            card = QFrame(objectName="acard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(4)
            cl.addWidget(QLabel(T("NOVITÀ"), objectName="atitolo"))
            for n in note:
                l = QLabel("•  " + str(n))
                l.setWordWrap(True)
                l.setStyleSheet("font-size:13px; font-weight:600;")
                cl.addWidget(l)
            self.corpo.addWidget(card)
        self.pulsanti([(T("Salta questa versione"), "ghost", lambda: self._fatto("salta")),
                       (T("Più tardi"), "ghost", lambda: self._fatto("dopo")),
                       (T("Aggiorna ora"), "accento", lambda: self._fatto("vai"))])

    def _fatto(self, v):
        self.scelta = v
        self.accept()


class Ponte(QObject):
    """Archivio e sincronia possono avvisare da un thread: qui si torna nel thread della finestra."""
    dati = Signal()
    stato = Signal()


# ───────────────────────── finestra principale ─────────────────────────

class Toast(QFrame):
    """Avviso in basso, con un pulsante se serve (come lo SnackBar del telefono)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 8, 10, 8)
        h.setSpacing(14)
        self.testo = QLabel()
        h.addWidget(self.testo)
        self.azione = QPushButton(T("Annulla"))
        self.azione.setCursor(Qt.CursorShape.PointingHandCursor)
        self.azione.clicked.connect(self._azione)
        h.addWidget(self.azione)
        self._a = None
        self._timer = QTimer(self, singleShot=True, interval=5000, timeout=self.hide)
        ombra(self, 30, 6, 90)
        self.hide()

    def mostra(self, testo, azione=None):
        """azione = (testo del pulsante, funzione) oppure una funzione (pulsante «Annulla»)."""
        if callable(azione):
            azione = (T("Annulla"), azione)
        self.testo.setText(testo)
        self._a = azione
        self.azione.setVisible(azione is not None)
        if azione:
            self.azione.setText(azione[0])
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 26)
        self.show()
        self.raise_()
        self._timer.start()

    def _azione(self):
        if self._a:
            self._a[1]()
        self.hide()


SEZIONI = [("home", T("Panoramica"), "grafico"), ("clienti", T("Clienti"), "persone"),
           ("preventivi", T("Preventivi"), "preventivo"), ("magazzino", T("Magazzino"), "magazzino"),
           ("andamento", T("Andamento"), "euro"), None, ("impostazioni", T("Impostazioni"), "impostazioni")]


class Regista(QObject):
    """Quando sincronizzare con Google Drive (come il Regista del telefono e di tk-note): subito all'avvio, fra poco
    dopo una modifica, ogni 30 secondi e quando si torna sulla finestra. Il lavoro gira in un thread; l'esito torna
    qui."""
    cambiato = Signal()
    _finito = Signal(str, object)

    def __init__(self, impostazioni):
        super().__init__()
        self.impostazioni = impostazioni
        self.lavoro = None
        self.in_corso = False
        self.esito = ""
        self._ancora = False
        self._attesa = QTimer(self, singleShot=True, interval=3000, timeout=self.subito)
        self._finito.connect(self._fine)

    @property
    def attiva(self):
        return self.lavoro is not None

    @property
    def da_ricollegare(self):
        """Google non accetta più il collegamento: nelle Impostazioni compare «Ricollega Google Drive»."""
        from tkclienti.sincro import RICOLLEGA
        return self.esito in RICOLLEGA

    @property
    def in_attesa(self):
        return self._attesa.isActive() or self._ancora

    def fra_poco(self):
        """Dopo una modifica."""
        if self.lavoro is None:
            return
        if self.in_corso:
            self._ancora = True
            return
        self._attesa.start()

    def subito(self):
        l = self.lavoro
        if l is None or self.in_corso:
            return
        self._attesa.stop()
        self.in_corso = True
        self._ancora = False
        self.cambiato.emit()
        threading.Thread(target=self._gira, args=(l,), daemon=True).start()

    def _gira(self, l):
        info = None
        try:
            info = l()
            esito = TUTTO_OK
        except Frase as e:
            esito = str(e)
        except ErroreRete as e:
            scrivi_log(f"sincronizzazione, rete: {e}")
            esito = T("Senza Internet: riprovo più tardi.")
        except Exception:  # noqa: BLE001
            scrivi_log("sincronizzazione non riuscita:\n" + traceback.format_exc())
            esito = T("Non riuscita: riprovo più tardi.")
        self._finito.emit(esito, info)

    def _fine(self, esito, info):
        self.in_corso = False
        if self.lavoro is None:  # scollegata nel frattempo
            self.esito = ""
            self.cambiato.emit()
            return
        self.esito = esito
        for k, v in (info or {}).items():
            self.impostazioni.setValue(k, v)
        self.cambiato.emit()
        if self._ancora:
            self.fra_poco()

    def cambia(self, nuovo):
        self.lavoro = nuovo
        self.esito = ""
        self._attesa.stop()
        self.cambiato.emit()


ICONA_STORE = ("tk-clienti", "tk-clienti - clienti, listino e preventivi")


class MainWindow(QMainWindow):
    """È anche il «contesto» che le pagine ricevono: archivio, impostazioni, sincronia e navigazione."""

    def __init__(self, impostazioni, archivio):
        super().__init__()
        self.impostazioni, self.archivio = impostazioni, archivio
        self.sincronia = Sincronia(archivio, impostazioni)
        self.accesso = AccessoGoogle(vault)
        self.regista = Regista(impostazioni)
        self.manifest = None
        self.check_thread = None
        self.lavori = []
        self.chiusura_per_aggiornamento = False
        self._in_sync = False
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(QIcon(render_icon(256)))
        self.resize(1320, 840)
        self.setMinimumSize(1080, 660)

        tela = QWidget(objectName="tela")
        self.setCentralWidget(tela)
        v = QVBoxLayout(tela)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(0)
        v.addWidget(self._testata())
        self.barra_sync = QProgressBar(objectName="sync")
        self.barra_sync.setTextVisible(False)
        self.barra_sync.setRange(0, 1)
        self.barra_sync.setValue(0)
        bs = QHBoxLayout()
        bs.setContentsMargins(16, 2, 16, 10)
        bs.addWidget(self.barra_sync)
        v.addLayout(bs)
        riga = QHBoxLayout()
        riga.setSpacing(16)
        riga.addWidget(self._barra_laterale())
        self.stack = QStackedWidget()
        riga.addWidget(self.stack, 1)
        v.addLayout(riga, 1)
        self.toast = Toast(tela)

        self.radici = {"home": PaginaHome(self), "clienti": PaginaClienti(self),
                       "preventivi": PaginaPreventivi(self), "magazzino": PaginaMagazzino(self),
                       "andamento": PaginaAndamento(self), "impostazioni": PaginaImpostazioni(self)}
        for p in self.radici.values():
            self.stack.addWidget(p)
            p.sporca = True
        self.sezione_attuale = "home"
        self.pila = []  # pagine aperte sopra la sezione (cliente, preventivo, articolo, moduli)

        self.ponte = Ponte()
        self._attesa_vista = QTimer(self, singleShot=True, interval=60, timeout=self.aggiorna_tutto)
        self.ponte.dati.connect(self._attesa_vista.start)
        self.ponte.stato.connect(self._stato_sync)
        archivio.ascolta(self.ponte.dati.emit)
        archivio.on_modifica = self._modificato
        self.sincronia.on_stato = self.ponte.stato.emit
        self.regista.cambiato.connect(self._stato_drive)

        for tasto, f in (("Ctrl+N", lambda: self.nuovo_preventivo()), ("Ctrl+Shift+N", lambda: self.modifica_cliente()),
                         ("Ctrl+F", self._ctrl_f), ("Esc", self._esc), ("F5", self.sincronizza_tutto)):
            QShortcut(QKeySequence(tasto), self, activated=f)

        # ogni 15 secondi: salva nei file collegati le modifiche ferme da 2 minuti
        self.giro = QTimer(self, interval=15000, timeout=self._salva_in_attesa)
        self.giro.start()
        # Google Drive: le novità degli altri dispositivi ogni 30 secondi
        self.giro_drive = QTimer(self, interval=30000, timeout=self.regista.subito)
        self.giro_drive.start()
        # coppia con tk-note: battito ogni 10 secondi, casella delle richieste ogni 2
        coppia.battito()
        self.timer_battito = QTimer(self, interval=10000, timeout=coppia.battito)
        self.timer_battito.start()
        self.timer_coppia = QTimer(self, interval=2000, timeout=self._arrivi)
        self.timer_coppia.start()
        self.sezione("home")
        self._stato_sync()

    # ── testata e barra laterale ──
    def _testata(self):
        t = QFrame(objectName="testata")
        t.setFixedHeight(76)
        h = QHBoxLayout(t)
        h.setContentsMargins(16, 10, 14, 10)
        h.setSpacing(12)
        logo = QLabel()
        pm = render_icon(88)
        pm.setDevicePixelRatio(2)
        logo.setPixmap(pm)
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(1)
        riga = QHBoxLayout()
        riga.setSpacing(8)
        riga.addWidget(etichetta(APP_TITLE, "marchio"))
        ver = QLabel(f"v{VERSION}")
        ver.setStyleSheet("color:#94a3b8; font-size:11px; font-weight:700; padding-top:4px;")
        riga.addWidget(ver)
        riga.addStretch(1)
        col.addLayout(riga)
        self.l_stato = etichetta("", "sotto")
        col.addWidget(self.l_stato)
        h.addLayout(col, 1)
        self.update_btn = pulsante("", self.mostra_aggiornamento, "aggiorna", "accento", "#ffffff")
        self.update_btn.hide()
        h.addWidget(self.update_btn)
        h.addWidget(pulsante(T("Nuovo preventivo"), lambda: self.nuovo_preventivo(), "preventivo+", "accento", "#ffffff",
                             T("Nuovo preventivo (Ctrl+N)")))
        h.addWidget(pulsante(T("Nuovo cliente"), lambda: self.modifica_cliente(), "persona+", "ghost", "#ffffff",
                             T("Nuovo cliente (Ctrl+Maiusc+N)")))
        self.b_sync = mini("aggiorna", T("Sincronizza adesso (F5)"), self.sincronizza_tutto, "#ffffff", "miniscuro")
        h.addWidget(self.b_sync)
        h.addWidget(mini("info", T("Informazioni"), self.informazioni, "#ffffff", "miniscuro"))
        return t

    def _barra_laterale(self):
        b = QFrame(objectName="barra")
        b.setFixedWidth(214)
        v = QVBoxLayout(b)
        v.setContentsMargins(10, 12, 10, 12)
        v.setSpacing(3)
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.b_nav = {}
        for s in SEZIONI:
            if s is None:
                linea = QFrame()
                linea.setFixedHeight(1)
                linea.setStyleSheet("background:#e2e8f0; margin:6px 6px;")
                v.addSpacing(6)
                v.addWidget(linea)
                v.addSpacing(6)
                continue
            k, testo, icona = s
            bt = QPushButton("  " + testo)
            bt.setObjectName("nav")
            bt.setCheckable(True)
            bt.setIcon(ic(icona, GRIGIO_500, 18))
            bt.setIconSize(QSize(18, 18))
            bt.setCursor(Qt.CursorShape.PointingHandCursor)
            bt.clicked.connect(lambda _=False, x=k: self.sezione(x))
            self.gruppo.addButton(bt)
            self.b_nav[k] = bt
            v.addWidget(bt)
        v.addStretch(1)
        return b

    # ── navigazione (le pagine chiamano questi) ──
    @property
    def finestra(self):
        return self

    def _pagina_attuale(self):
        return self.pila[-1] if self.pila else self.radici[self.sezione_attuale]

    def _mostra(self, p):
        self.stack.setCurrentWidget(p)
        if p.sporca:
            p.aggiorna()

    def _togli(self, p):
        p.lascia()
        self.stack.removeWidget(p)
        p.deleteLater()

    def _chiudi_pila(self):
        while self.pila:
            self._togli(self.pila.pop())

    def sezione(self, k):
        self._chiudi_pila()
        self.sezione_attuale = k
        for chiave, bt in self.b_nav.items():
            bt.setChecked(chiave == k)
        for chiave, icona in ((s[0], s[2]) for s in SEZIONI if s):
            self.b_nav[chiave].setIcon(ic(icona, ACCENTO_SCURO if chiave == k else GRIGIO_500, 18))
        self._mostra(self.radici[k])

    def _apri(self, p):
        self.pila.append(p)
        self.stack.addWidget(p)
        self.stack.setCurrentWidget(p)
        p.aggiorna()

    def sostituisci_con(self, fabbrica):
        """La pagina in cima lascia il posto a un'altra (es. dopo il salvataggio di un modulo)."""
        if self.pila:
            self._togli(self.pila.pop())
        self._apri(fabbrica())

    def indietro(self):
        if not self.pila:
            return
        self._togli(self.pila.pop())
        self._mostra(self._pagina_attuale())

    def _ctrl_f(self):
        p = self._pagina_attuale()
        if hasattr(p, "cerca_dentro") and p.cerca_dentro():
            return
        self.sezione("clienti")
        self.radici["clienti"].cerca_dentro()

    def _esc(self):
        p = self._pagina_attuale()
        if hasattr(p, "esc") and p.esc():
            return
        self.indietro()

    def apri_cliente(self, cid):
        self._apri(PaginaCliente(self, cid))

    def modifica_cliente(self, c=None):
        self._apri(PaginaModificaCliente(self, c))

    def apri_preventivo(self, pid):
        self._apri(PaginaPreventivo(self, pid))

    def pagina_modulo_preventivo(self, preventivo_id=0, cliente_id=0):
        return PaginaModuloPreventivo(self, preventivo_id=preventivo_id, cliente_id=cliente_id)

    def nuovo_preventivo(self, cliente_id=0):
        self._apri(self.pagina_modulo_preventivo(cliente_id=cliente_id))

    def modifica_preventivo(self, pid):
        self._apri(self.pagina_modulo_preventivo(preventivo_id=pid))

    def apri_articolo(self, aid):
        self._apri(PaginaArticolo(self, aid))

    def avvisa(self, testo, azione=None):
        self.toast.mostra(testo, azione)

    def scrivi_log(self, testo):
        scrivi_log(testo)

    def aggiorna_tutto(self):
        for p in list(self.radici.values()) + self.pila:
            p.sporca = True
        self._pagina_attuale().aggiorna()

    def lavoro(self, fn, fatto, titolo, sotto=T("Un momento…")):
        """fn() in un thread con la finestra di attesa; fatto(risultato) torna qui. Errori: frase gentile."""
        attesa = Attesa(self, titolo, sotto)
        w = Worker(fn, self)
        self.lavori.append(w)

        def fine(r):
            attesa.accept()
            self.lavori.remove(w)
            try:
                fatto(r)
            except Exception:  # noqa: BLE001
                scrivi_log("dopo il lavoro:\n" + traceback.format_exc())

        def errore(e):
            attesa.reject()
            self.lavori.remove(w)
            scrivi_log(f"{titolo}: {e!r}")
            from tkclienti.sincronia import frase_errore
            avviso(self, frase_errore(T("Operazione non riuscita."), e), T("Non riuscito"), "errore")
        w.done.connect(fine)
        w.failed.connect(errore)
        QTimer.singleShot(0, w.start)
        attesa.exec()

    def _in_sottofondo(self, fn, fatto=None):
        """Senza finestra di attesa (sincronizzazione automatica)."""
        w = Worker(fn, self)
        self.lavori.append(w)

        def fine(r):
            self.lavori.remove(w)
            if fatto:
                fatto(r)

        def errore(e):
            self.lavori.remove(w)
            scrivi_log(f"sottofondo: {e!r}")
        w.done.connect(fine)
        w.failed.connect(errore)
        w.start()

    # ── sincronizzazione con i file collegati ──
    def _modificato(self, d):
        self.sincronia.pianifica(d)
        self.regista.fra_poco()
        self.ponte.stato.emit()

    def _collegati(self):
        return [d for d in (LISTINO, CLIENTI, PREVENTIVI) if self.impostazioni.file(d).collegato]

    def _stato_sync(self):
        s = self.sincronia
        collegati = self._collegati()
        r = self.regista
        if r.attiva:
            if r.in_corso:
                self.barra_sync.setRange(0, 0)
                testo = T("Sto sincronizzando con Google Drive…")
            else:
                self.barra_sync.setRange(0, 1)
                self.barra_sync.setValue(0)
                if r.esito == TUTTO_OK:
                    u = self._intero("drive_ultima")
                    testo = T("Sincronizzato con Google Drive") + (f" · {data_ora(u)}" if u else "")
                else:
                    testo = r.esito or T("Google Drive collegato")
            self.l_stato.setText(testo)
            return
        if s.occupati or self._in_sync:
            self.barra_sync.setRange(0, 0)
            testo = T("Sto sincronizzando i file…")
        else:
            self.barra_sync.setRange(0, 1)
            self.barra_sync.setValue(0)
            if not collegati:
                testo = T("Clienti, listino con magazzino e preventivi in PDF")
            elif s.in_attesa:
                testo = T("Modifiche da salvare nei file: partono fra poco")
            else:
                ultimo = max((self.impostazioni.file(d).ultimo for d in collegati), default=0)
                testo = T("File sincronizzati") + (f" · {data_ora(ultimo)}" if ultimo else "")
        self.l_stato.setText(testo)

    def _salva_in_attesa(self):
        if self.sincronia.da_salvare() and not self._in_sync:
            self._in_sottofondo(self.sincronia.salva_in_attesa, lambda _: self._stato_sync())
        else:
            self._stato_sync()

    def _intero(self, k):
        try:
            return int(self.impostazioni.value(k, 0) or 0)
        except (TypeError, ValueError):
            return 0

    def aggiorna_impostazioni(self):
        p = self.radici["impostazioni"]
        p.sporca = True
        if self._pagina_attuale() is p:
            p.aggiorna()

    def _stato_drive(self):
        self._stato_sync()
        v = self.impostazioni.value("coppia_nuovo", False)
        if v is True or str(v).lower() == "true":
            # arrivato qualcosa da tk-note su un altro dispositivo: avviso con «Apri» e riquadro in Panoramica
            self.impostazioni.setValue("coppia_nuovo", False)
            a = coppia.arrivo(self.impostazioni)
            if a:
                self.avvisa(a["testo"], (T("Apri"), lambda: coppia.apri_arrivo(self)))
            self.aggiorna_tutto()
        else:
            self.aggiorna_impostazioni()

    # ── Google Drive ──
    def _lavoro_sync(self):
        """Gira nel thread del regista: niente finestre qui."""
        temp = os.path.join(data_dir(), "tmp")
        os.makedirs(temp, exist_ok=True)
        cartella_drive.segui(self)  # la cartella scelta su un altro dispositivo
        drive = cartella_drive.drive_scelto(self)
        prima = self.impostazioni.agg_intestazione
        s = SincroClienti(self.archivio, self.impostazioni, drive, self.impostazioni.dispositivo, temp)
        s.esegui()
        coppia.unisci_doppioni(self.archivio)
        info = {}
        if coppia.giro_nuvola(self, drive):  # presenza e messaggi da tk-note
            info["coppia_nuovo"] = True
        info |= {"drive_ultima": int(time.time() * 1000), "drive_altri": s.altri,
                "drive_ultimo_altri": int(s.ultimo_altri.timestamp() * 1000) if s.ultimo_altri else 0}
        if self.impostazioni.agg_intestazione != prima:
            info["intestazione_arrivata"] = True
        if not self.impostazioni.drive_account:
            try:
                info["drive_account"] = drive.account()
            except Exception:  # noqa: BLE001
                pass
        return info

    def svuota_drive(self, drive):
        """Toglie i file di tk-clienti da [drive] (dopo uno spostamento di cartella)."""
        temp = os.path.join(data_dir(), "tmp")
        os.makedirs(temp, exist_ok=True)
        SincroClienti(self.archivio, self.impostazioni, drive, self.impostazioni.dispositivo, temp).svuota()

    def avvia_drive(self):
        if self.impostazioni.drive and self.accesso.collegato():
            self.regista.cambia(self._lavoro_sync)
            self.regista.subito()

    def collega_drive(self):
        from tkclienti.grafica import conferma
        collegati = [d for d in (CLIENTI, PREVENTIVI) if self.impostazioni.file(d).collegato]
        testo = (T("Clienti, preventivi, listino e intestazione vengono salvati in una cartella del tuo Google "
                 "Drive che crei o scegli subito dopo, e restano uguali su tutti i computer e i telefoni collegati allo stesso account. "
                 "tk-clienti non vede gli altri tuoi file."))
        if collegati:
            testo += (T("\n\nI file collegati di clienti e preventivi non serviranno più: restano dove sono e potrai "
                      "sempre importarli o esportarli."))
        testo += T("\n\nSi apre il browser: scegli l'account e lascia spuntato il permesso su Google Drive.")
        if not conferma(self, T("Collegare Google Drive?"), testo, si=T("Collega"), tipo="domanda"):
            return
        # prima si salvano nei file le modifiche in attesa, così i file collegati restano completi
        try:
            self.sincronia.salva_in_attesa(tutti=True)
        except Exception:  # noqa: BLE001
            scrivi_log("salvataggio prima di Drive:\n" + traceback.format_exc())
        stop = {"v": False}
        attesa = Attesa(self, T("Collegamento a Google Drive"), T("Completa l'accesso nel browser che si è aperto, poi "
                                                             "torna qui."), annullabile=True)
        attesa.annullato.connect(lambda: stop.__setitem__("v", True))
        w = Worker(lambda: self.accesso.collega(annullato=lambda: stop["v"]), self)

        def fatto(email):
            attesa.accept()
            self.impostazioni.imposta_drive(True, email or "")
            for d in collegati:
                self.impostazioni.scollega(d)
            if collegati:
                self.avvisa(T("I file collegati di clienti e preventivi sono stati scollegati"))
            cartella_drive.dopo_collegamento(self)

        def fallito(e):
            attesa.reject()
            if stop["v"]:
                return
            if isinstance(e, Frase):
                avviso(self, str(e))
            else:
                scrivi_log(f"collegamento Drive: {e!r}")
                avviso(self, T("Non sono riuscito a collegare Google Drive. Controlla la connessione e riprova."))
        w.done.connect(fatto)
        w.failed.connect(fallito)
        w.start()
        attesa.exec()

    def scollega_drive(self, cancella=False):
        from tkclienti.grafica import conferma
        if cancella:
            ok = conferma(self, T("Cancellare i dati su Google Drive?"),
                          T("Quello che c'è su questo computer resta. Gli altri dispositivi collegati li caricheranno di "
                          "nuovo: scollega prima quelli."), si=T("Cancella"), tipo="cestino")
        else:
            ok = conferma(self, T("Scollegare Google Drive?"),
                          T("I dati restano su questo computer e su Google Drive, ma non si sincronizzano più."),
                          si=T("Scollega"), tipo="domanda")
        if not ok:
            return
        if self.regista.in_corso:
            avviso(self, T("Sto sincronizzando: riprova fra poco."))
            return
        vecchio = self.regista.lavoro
        self.regista.cambia(None)

        def lavoro():
            if cancella:
                temp = os.path.join(data_dir(), "tmp")
                os.makedirs(temp, exist_ok=True)
                SincroClienti(self.archivio, self.impostazioni, cartella_drive.drive_scelto(self), self.impostazioni.dispositivo,
                              temp).svuota()
            c = coppia.coppia_nuvola(self)
            c.svuota() if cancella else c.togli_presenza()
            self.accesso.scollega()

        def fatto(_):
            self.impostazioni.imposta_drive(False)
            self.regista.cambiato.emit()
            self.avvisa(T("Google Drive scollegato"))

        attesa = Attesa(self, T("Scollego Google Drive"), T("Un momento…"))
        w = Worker(lavoro, self)

        def fine(r):
            attesa.accept()
            fatto(r)

        def fallito(e):
            attesa.reject()
            self.regista.cambia(vecchio)
            scrivi_log(f"scollegamento Drive: {e!r}")
            avviso(self, T("Non sono riuscito a scollegare Google Drive. Controlla la connessione e riprova."))
        w.done.connect(fine)
        w.failed.connect(fallito)
        w.start()
        attesa.exec()

    def sincronizza_tutto(self):
        if self.regista.attiva:
            self.regista.subito()
            if not self._collegati():
                return
        if not self._collegati():
            self.sezione("impostazioni")
            self.avvisa(T("Collega i file del listino, dei clienti e dei preventivi per averli uguali sul telefono"))
            return
        if self._in_sync:
            return
        self._in_sync = True
        self._stato_sync()

        def fatto(testo):
            self._in_sync = False
            self._stato_sync()
            if testo:
                self.avvisa(testo)

        def lavoro():
            try:
                return self.sincronia.sincronizza_tutto()
            finally:
                self._in_sync = False
        self._in_sottofondo(lavoro, fatto)

    def _di_nuovo_qui(self):
        """Di nuovo sulla finestra: il telefono può aver cambiato i file."""
        if self._in_sync or not self._collegati():
            return
        self._in_sync = True
        self._stato_sync()

        def lavoro():
            try:
                try:
                    self.sincronia.listino_da_file(forza=False)
                except Exception:  # noqa: BLE001
                    pass
                return self.sincronia.in_primo_piano()
            finally:
                self._in_sync = False

        def fatto(messaggi):
            self._stato_sync()
            if messaggi:
                self.avvisa(" · ".join(messaggi))
        self._in_sottofondo(lavoro, fatto)

    def all_avvio(self):
        self.avvia_drive()
        if not self._collegati():
            return
        self._in_sync = True
        self._stato_sync()

        def lavoro():
            try:
                return self.sincronia.all_avvio()
            finally:
                self._in_sync = False

        def fatto(messaggi):
            self._stato_sync()
            if messaggi:
                self.avvisa(" · ".join(messaggi))
        self._in_sottofondo(lavoro, fatto)

    # ── coppia con tk-note ──
    def _arrivi(self):
        if QApplication.activeModalWidget() is not None:
            return  # una finestra di dialogo aperta: la richiesta aspetta
        if coppia.controlla_arrivi(self):
            self._in_primo_piano()

    def _in_primo_piano(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    # ── finestra ──
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(0, self._arrivi)
            self._di_nuovo_qui()
            self.regista.subito()
        super().changeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.mostra(self.toast.testo.text(), self.toast._a)

    def closeEvent(self, e):
        coppia.battito(chiuso=True)
        for w in list(self.lavori):
            w.wait(20000)
        r = self.regista
        if not self.chiusura_per_aggiornamento and r.attiva and (r.in_attesa or r.in_corso):
            # quello che aspettava parte prima di chiudere (al massimo 20 secondi)
            from PySide6.QtCore import QEventLoop
            loop = QEventLoop()
            QTimer.singleShot(20000, loop.quit)
            r.cambiato.connect(lambda: (not r.in_corso) and loop.quit())
            self.l_stato.setText(T("Sincronizzo con Google Drive prima di chiudere…"))
            if not r.in_corso:
                r.subito()
            if r.in_corso:
                loop.exec()
        if self.sincronia.in_attesa:  # anche prima di un aggiornamento: niente modifiche perse
            self.l_stato.setText(T("Salvo nei file prima di chiudere…"))
            QApplication.processEvents()
            try:
                self.sincronia.salva_in_attesa(tutti=True)
            except Exception:  # noqa: BLE001
                scrivi_log("salvataggio alla chiusura:\n" + traceback.format_exc())
        e.accept()

    # ── informazioni e aggiornamenti ──
    def informazioni(self):
        from tkclienti.tk_licenza_qt import InformazioniDialog
        InformazioniDialog(
            pro.licenza(), APP_TITLE, VERSION, T("Clienti, listino con magazzino e preventivi in PDF. Gli stessi dati "
                                               "dell'app per telefono."),
            render_icon(136), ACCENTO,
            dati=[(T("I tuoi dati"), data_dir(), T("Clienti, listino e preventivi restano su questo computer e, se colleghi "
                                              "Google Drive, nella cartella che scegli del tuo Drive (tk-clienti non "
                                              "vede gli altri tuoi file)."))],
            url_sorgente=URL_SORGENTE, cartella_licenze=cartella_licenze(),
            # Microsoft Store: gli aggiornamenti li gestisce Windows; l'icona sul Desktop la fa tk_icona_store
            su_aggiornamenti=None if da_store() else lambda: self.check_updates(True),
            su_icona_desktop=self._icona_desktop if IS_WIN else None,
            altrove=(T("C'è anche per Android e iPhone"), "https://pietrodefilippis.it/app/"), parent=self).exec()

    def _icona_desktop(self):
        if da_store():
            try:
                tk_icona_store.crea(*ICONA_STORE)
            except OSError as exc:
                scrivi_log(f"icona sul Desktop: {exc!r}")
                avviso(self, T("Non riesco a creare l'icona sul Desktop: riprova, oppure apri il programma dal menu Start."))
                return
            avviso(self, T("Icona creata sul Desktop."), tipo="ok")
            return
        try:
            path = create_desktop_shortcut()
        except Exception as exc:  # noqa: BLE001
            scrivi_log(f"icona sul Desktop: {exc!r}")
            avviso(self, T("Non sono riuscito a creare l'icona sul Desktop."))
            return
        avviso(self, T("Icona creata sul Desktop:\n{0}", path), tipo="ok")

    def show_update_button(self, versione):
        self.update_btn.setVisible(bool(versione))
        if versione:
            self.update_btn.setText(T("Aggiorna a {0}", versione))

    def check_updates(self, manuale):
        if da_store():
            return
        if self.check_thread is not None and self.check_thread.isRunning():
            return
        if not manuale and time.time() - float(self.impostazioni.value("last_check", 0)) < updater.CHECK_INTERVAL:
            c = self.impostazioni.value("available", "")
            if c and updater.is_newer(c):
                self.show_update_button(c)
            return
        self.check_thread = Worker(updater.fetch_manifest, self)
        self.check_thread.done.connect(lambda m: self._controllato(m, manuale))
        self.check_thread.failed.connect(lambda e: self._controllato(None, manuale))
        self.check_thread.start()

    def _controllato(self, manifest, manuale):
        if manifest is None:
            if manuale:
                avviso(self, T("Non riesco a controllare gli aggiornamenti: verifica la connessione a internet."),
                       tipo="avviso")
            return
        self.impostazioni.setValue("last_check", time.time())
        versione = str(manifest["version"])
        if not updater.is_newer(versione):
            self.impostazioni.setValue("available", "")
            self.show_update_button(None)
            if manuale:
                avviso(self, T("Hai già l'ultima versione di {0} ({1}).", APP_TITLE, VERSION), tipo="ok")
            return
        self.manifest = manifest
        self.impostazioni.setValue("available", versione)
        self.show_update_button(versione)
        if manuale or self.impostazioni.value("skip_version", "") != versione:
            self.mostra_aggiornamento()

    def mostra_aggiornamento(self):
        if self.manifest is None:
            self.check_updates(True)
            return
        d = FinestraAggiornamento(self, self.manifest)
        d.exec()
        if d.scelta == "salta":
            self.impostazioni.setValue("skip_version", str(self.manifest["version"]))
        elif d.scelta == "vai":
            self.avvia_aggiornamento()

    def avvia_aggiornamento(self):
        asset = updater.asset_for(self.manifest)
        if asset is None:
            avviso(self, T("Questa versione non è ancora disponibile per il tuo sistema."))
            return
        if not is_installed():
            avviso(self, T("Stai usando la versione di sviluppo: l'aggiornamento automatico funziona solo con la "
                         "versione installata."))
            return
        try:
            self.sincronia.salva_in_attesa(tutti=True)
        except Exception:  # noqa: BLE001
            pass
        dest = os.path.join(updater.download_dir(), os.path.basename(asset["url"].split("?")[0]))
        prog = Attesa(self, T("Aggiornamento in corso"), T("Scarico {0} {1}", APP_TITLE, self.manifest['version']), True)
        prog.show()
        self.dl_thread = t = DownloadThread(asset["url"], dest, asset.get("sha256"), self)

        def ok(path):
            prog.barra.setRange(0, 0)
            prog.stato.setText(T("Installazione dell'aggiornamento…"))
            try:
                updater.apply_update(path, new_version=str(self.manifest["version"]))
            except Exception as exc:  # noqa: BLE001
                prog.close()
                scrivi_log(f"aggiornamento: {exc!r}")
                avviso(self, T("Aggiornamento non riuscito: riprova più tardi."))
                return
            self.chiusura_per_aggiornamento = True
            QTimer.singleShot(300, QApplication.instance().quit)

        def ko(msg):
            prog.close()
            if msg:
                scrivi_log(f"download aggiornamento: {msg}")
                avviso(self, T("Aggiornamento non riuscito: controlla la connessione e riprova."))
        prog.annullato.connect(t.cancel)
        t.progress.connect(lambda d, tot: prog.avanzamento(d, tot, T("{0} di {1}", dimensione(int(d)), dimensione(int(tot)))))
        t.ok.connect(ok)
        t.failed.connect(ko)
        t.start()


# ───────────────────────── avvio ─────────────────────────

def apri_archivio():
    a = Archivio(apri_database(os.path.join(data_dir(), NOME_DATABASE)))
    a.ricarica()
    return a


def cli_update_test(argv):
    """Prova dell'aggiornamento automatico dal pacchetto (build Mac e Linux): registro in update-test.log."""
    url = argv[argv.index("--update-test") + 1]
    log = os.path.join(log_dir(), "update-test.log")

    def write(msg):
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}" + chr(10))

    try:
        m = updater.fetch_manifest(url)
        write(f"manifest {m['version']} (installata {VERSION})")
        if not updater.is_newer(m["version"]):
            write("nessun aggiornamento")
            return 0
        asset = updater.asset_for(m)
        if asset is None:
            write("nessun file firmato per questo sistema nel manifest: aggiornamento rifiutato")
            return 2
        dest = os.path.join(updater.download_dir(), os.path.basename(asset["url"].split("?")[0]))
        updater.download(asset["url"], dest, asset.get("sha256"))
        write(f"scaricato e verificato: {dest}")
        if not is_installed():
            write("versione di sviluppo: aggiornamento non applicato")
            return 3
        updater.apply_update(dest, relaunch="--no-relaunch" not in argv, new_version=m["version"])
        write("installazione avviata")
        return 0
    except Exception as exc:  # noqa: BLE001
        write(f"ERRORE: {exc}")
        return 1


def _prepara_app():
    app = QApplication(sys.argv)
    app.licenza = pro.crea_licenza(VERSION)
    app.setApplicationName(APP_TITLE)
    app.setQuitOnLastWindowClosed(True)
    if IS_LINUX:
        from tkclienti.util import LINUX_DESKTOP_ID
        app.setDesktopFileName(LINUX_DESKTOP_ID)
        from tkclienti.tk_linux_qt import instrada_link
        instrada_link(app)
    app.setStyle("Fusion")
    from tkclienti.tk_licenza_qt import stile_caselle_globale
    app.setStyleSheet(stile_completo() + stile_caselle_globale())
    import PySide6
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    # finestre standard di Qt (pulsanti, calendario, stampa) nella lingua del programma: l'inglese è già il loro
    QLocale.setDefault(QLocale(QT[LINGUA]))
    tr = QTranslator(app)
    for cartella in (os.path.join(os.path.dirname(PySide6.__file__), "translations"),
                     QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
                     os.path.join(APP_ROOT, "assets")):  # assets: programma compilato per lo Store
        if LINGUA != "en" and tr.load("qtbase_" + {"zh": "zh_CN"}.get(LINGUA, LINGUA), cartella):
            app.installTranslator(tr)
            break
    if IS_WIN:
        f = QFont("Segoe UI", 10)
        if LINGUA == "zh":  # senza, Windows può scegliere un carattere giapponese per il cinese
            f.setFamilies(["Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"])
        app.setFont(f)
    app.setWindowIcon(QIcon(render_icon(256)))
    return app


def main():
    argv = sys.argv[1:]
    if "--update-test" in argv:
        sys.exit(cli_update_test(argv))
    if "--prova-store" in argv:
        from tkclienti.prova_store import run as prova_store
        i = argv.index("--prova-store")
        prova_store(argv[i + 1], argv[i + 2])
    selftest = argv[argv.index("--selftest") + 1] if "--selftest" in argv else ""
    if selftest:
        import tempfile
        os.environ["TKCLIENTI_DATA"] = tempfile.mkdtemp(prefix="tkclienti-selftest-")
    app = _prepara_app()
    impostazioni = Impostazioni(Settings())
    archivio = apri_archivio()
    if selftest:
        from tkclienti import demo
        demo.riempi(archivio, impostazioni)
        win = MainWindow(impostazioni, archivio)
        demo.foto(app, win, selftest)
        return
    if IS_LINUX:
        try:
            from tkclienti.util import install_linux_menu
            install_linux_menu()
        except Exception:  # noqa: BLE001
            pass
    win = MainWindow(impostazioni, archivio)
    win.show()

    def primo_avvio():
        if not impostazioni.value("welcome_ok", False):
            pro.benvenuto(win, BENVENUTO_RIGHE)
            impostazioni.setValue("welcome_ok", True)
        win.all_avvio()
        win.check_updates(False)
        pro.invito(win)
    QTimer.singleShot(300, primo_avvio)
    if da_store():  # icona sul Desktop una volta sola; il segno sta nei dati privati del pacchetto (LocalState)
        QTimer.singleShot(3000, lambda: tk_icona_store.primo_avvio(*ICONA_STORE))
    sys.exit(app.exec())
