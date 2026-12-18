"""Pezzi comuni delle pagine di tk-clienti: pagina con testata e contenuto che scorre, card, avatar, pastiglie,
campi dei moduli, scelta a segmenti, righe di informazione (gli stessi elementi dell'app per telefono)."""
import os

from PySide6.QtCore import QDate, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDoubleValidator, QFont
from PySide6.QtWidgets import (QButtonGroup, QCalendarWidget, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from tkclienti import ACCENTO, ACCENTO_CHIARO, ACCENTO_SCURO
from tkclienti.grafica import (GRIGIO_200, GRIGIO_300, GRIGIO_400, GRIGIO_500, NAVY, ROSSO, CalendarioTk, Cliccabile, TkDialog,
                               etichetta, ic, mini, ombra, pulsante)
from tkclienti.grafica import (Pagina, apri_url, card, casella_ricerca, colonne, info_riga, svuota,  # noqa: F401
                               titolo_card, titolo_sezione)
from tkclienti.lingua import T

VERDE = "#16a34a"
VERDE_SCURO = "#15803d"
VERDE_CHIARO = "#dcfce7"
AMBRA = "#d97706"
AMBRA_SCURO = "#b45309"
AMBRA_CHIARO = "#fef3c7"
ROSSO_CHIARO = "#fee2e2"
NAVY_3 = "#334155"
COLORI_AVATAR = ["#2563EB", "#E39A2E", "#16A34A", "#7C3AED", "#DC2626", "#0E9AA7", "#DB2777", "#4F46E5"]
COLORI_STATO = {"BOZZA": (GRIGIO_500, "#f1f5f9"), "INVIATO": (ACCENTO_SCURO, ACCENTO_CHIARO),
                "ACCETTATO": (VERDE_SCURO, VERDE_CHIARO), "RIFIUTATO": (ROSSO, ROSSO_CHIARO)}
# nei dati lo stato resta in italiano (lo legge anche il telefono): qui il nome da mostrare
NOMI_STATO = {"BOZZA": T("Bozza"), "INVIATO": T("Inviato"), "ACCETTATO": T("Accettato"), "RIFIUTATO": T("Rifiutato")}


def nome_stato(stato):
    return NOMI_STATO.get(stato) or stato.capitalize()


# ───────────────────────── card e testi ─────────────────────────

def pilla(testo, colore, fondo=None):
    l = QLabel(testo.upper())
    fondo = fondo or "transparent"
    bordo = colore if fondo == "transparent" else fondo
    l.setStyleSheet(f"background:{fondo}; color:{colore}; border:1px solid {bordo}; border-radius:9px; "
                    f"padding:1px 8px; font-size:10.5px; font-weight:800; letter-spacing:.5px;")
    l.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
    return l


def pilla_stato(stato):
    c, f = COLORI_STATO.get(stato, (GRIGIO_500, "#f1f5f9"))
    return pilla(nome_stato(stato), c, f)


def codice_articolo(codice):
    l = QLabel(codice)
    l.setStyleSheet(f"background:{ACCENTO_CHIARO}; color:{ACCENTO_SCURO}; border-radius:6px; padding:1px 7px; "
                    f"font-size:12px; font-weight:800; font-family:Consolas,'DejaVu Sans Mono',monospace;")
    l.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)
    return l


def avatar(nome, lato=42):
    """Avatar a iniziali, colore fisso per nome (lo stesso calcolo del telefono)."""
    parole = [p for p in nome.strip().split() if p][:2]
    iniziali = "".join(p[0].upper() for p in parole) or "?"
    h = 0
    for cu in _code_units(nome.lower()):
        h = (31 * h + cu) & 0x7FFFFFFF
    colore = GRIGIO_500 if not nome.strip() else COLORI_AVATAR[h % len(COLORI_AVATAR)]
    l = QLabel(iniziali)
    l.setFixedSize(lato, lato)
    l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    q = QColor(colore)
    l.setStyleSheet(f"background:rgba({q.red()},{q.green()},{q.blue()},30); color:{colore}; border-radius:{int(lato * .33)}px; font-weight:800; "
                    f"font-size:{int(lato * .36)}px;")
    return l


def _code_units(s):
    """Le unità UTF-16 della stringa, come codeUnits di Dart."""
    b = s.encode("utf-16-le")
    return [b[i] | (b[i + 1] << 8) for i in range(0, len(b), 2)]


# ───────────────────────── campi dei moduli ─────────────────────────

class Campo(QWidget):
    """Etichetta sopra e casella (una riga o più righe), con l'errore sotto."""
    cambiato = Signal(str)

    def __init__(self, etichetta_, testo="", righe=1, suggerimento="", numeri=False, maiuscolo=False):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 4)
        v.setSpacing(4)
        self.l = QLabel(etichetta_)
        self.l.setStyleSheet(f"color:{GRIGIO_500}; font-size:12px; font-weight:700;")
        v.addWidget(self.l)
        self.maiuscolo = maiuscolo
        if righe > 1:
            self.e = QPlainTextEdit(testo)
            self.e.setObjectName("campolungo")
            self.e.setFixedHeight(28 + righe * 20)
            # di suo una casella a più righe chiede tutto lo spazio che avanza: la card si stirava e restava un vuoto
            self.e.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.e.setTabChangesFocus(True)
            if suggerimento:
                self.e.setPlaceholderText(suggerimento)
            self.e.textChanged.connect(lambda: self.cambiato.emit(self.testo()))
        else:
            self.e = QLineEdit(testo)
            if suggerimento:
                self.e.setPlaceholderText(suggerimento)
            if numeri:
                self.e.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.e.textChanged.connect(self.cambiato.emit)
        v.addWidget(self.e)
        self.err = QLabel("")
        self.err.setStyleSheet(f"color:{ROSSO}; font-size:12px; font-weight:700;")
        self.err.hide()
        v.addWidget(self.err)

    def testo(self):
        t = self.e.toPlainText() if isinstance(self.e, QPlainTextEdit) else self.e.text()
        return t.upper() if self.maiuscolo else t

    def imposta(self, t):
        if isinstance(self.e, QPlainTextEdit):
            self.e.setPlainText(t)
        else:
            self.e.setText(t)

    def errore(self, t):
        self.err.setText(t or "")
        self.err.setVisible(bool(t))
        self.e.setStyleSheet(f"border:1px solid {ROSSO};" if t else "")


def griglia_campi(campi, colonne=2):
    """Campi affiancati in colonne (es. CAP e Provincia)."""
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(12)
    g.setVerticalSpacing(2)
    for i, c in enumerate(campi):
        g.addWidget(c, i // colonne, i % colonne)
    return w


class Scelta(QWidget):
    """Scelta a segmenti (come Scelta del telefono): voci = [(valore, testo)]."""
    cambiata = Signal(object)

    def __init__(self, voci, valore, colore=NAVY):
        super().__init__()
        self.valore = valore
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 4, 4, 4)
        h.setSpacing(4)
        self.setObjectName("scelta")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QWidget#scelta {{ background:#e9edf3; border-radius:12px; }}"
                           f"QPushButton {{ background:transparent; border:0; border-radius:9px; min-height:32px;"
                           f" color:{GRIGIO_500}; font-weight:800; }}"
                           f"QPushButton:hover {{ background:rgba(255,255,255,.6); }}"
                           f"QPushButton:checked {{ background:#fff; color:{colore}; }}")
        self.gruppo = QButtonGroup(self)
        self.b = {}
        for v, t in voci:
            b = QPushButton(t)
            b.setCheckable(True)
            b.setChecked(v == valore)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, x=v: self._scegli(x))
            self.gruppo.addButton(b)
            self.b[v] = b
            h.addWidget(b, 1)

    def _scegli(self, v):
        if v != self.valore:
            self.valore = v
            self.cambiata.emit(v)


def riga_pulsanti(*pulsanti, stretch_prima=True):
    h = QHBoxLayout()
    h.setSpacing(8)
    if stretch_prima:
        h.addStretch(1)
    for b in pulsanti:
        h.addWidget(b)
    return h


def nota_ambra(testo):
    l = QLabel(testo)
    l.setWordWrap(True)
    l.setStyleSheet(f"background:{AMBRA_CHIARO}; color:{AMBRA_SCURO}; border-radius:10px; padding:9px 12px; "
                    f"font-size:12px; font-weight:600;")
    return l


def nota_blu(testo):
    l = QLabel(testo)
    l.setWordWrap(True)
    l.setStyleSheet(f"background:{ACCENTO_CHIARO}; color:{ACCENTO_SCURO}; border-radius:12px; padding:10px 14px; "
                    f"font-size:12.5px; font-weight:700;")
    return l


def scegli_data(parent, ms_iniziale):
    """Calendario in una finestra TK; restituisce QDate o None."""
    from datetime import datetime
    d = TkDialog(parent, 400)
    d.testa(None, T("Data del preventivo"))
    cal = CalendarioTk()
    dt = datetime.fromtimestamp(ms_iniziale / 1000)
    cal.setSelectedDate(QDate(dt.year, dt.month, dt.day))
    d.corpo.addWidget(cal)
    esito = {"v": None}

    def ok():
        esito["v"] = cal.selectedDate()
        d.accept()
    cal.activated.connect(lambda _: ok())

    def oggi():  # torna al giorno di oggi da qualsiasi mese
        o = QDate.currentDate()
        cal.setSelectedDate(o)
        cal.setCurrentPage(o.year(), o.month())
    d.pulsanti([(T("Oggi"), "ghost", oggi), (T("Annulla"), "ghost", d.reject), (T("Scegli"), "accento", ok)])
    d.exec()
    return esito["v"]


# ───────────────────────── pagina di base ─────────────────────────

