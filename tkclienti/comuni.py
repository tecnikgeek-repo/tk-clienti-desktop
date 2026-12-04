"""Pezzi comuni delle pagine di tk-clienti: pagina con testata e contenuto che scorre, card, avatar, pastiglie,
campi dei moduli, scelta a segmenti, righe di informazione (gli stessi elementi dell'app per telefono)."""
import os

from PySide6.QtCore import QDate, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDoubleValidator, QFont
from PySide6.QtWidgets import (QButtonGroup, QCalendarWidget, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from tkclienti import ACCENTO, ACCENTO_CHIARO, ACCENTO_SCURO
from tkclienti.grafica import (GRIGIO_200, GRIGIO_300, GRIGIO_400, GRIGIO_500, NAVY, ROSSO, Cliccabile, TkDialog,
                               etichetta, ic, mini, ombra, pulsante)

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


def svuota(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif it.layout() is not None:
            svuota(it.layout())


def apri_url(url):
    QDesktopServices.openUrl(QUrl(url))


# ───────────────────────── card e testi ─────────────────────────

def card(cliccabile=False, margini=(18, 16, 18, 16), spazio=8):
    """Card bianca; restituisce (card, layout verticale interno)."""
    c = Cliccabile("card") if cliccabile else QFrame(objectName="cardfissa")
    c.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    v = QVBoxLayout(c)
    v.setContentsMargins(*margini)
    v.setSpacing(spazio)
    return c, v


def titolo_card(testo, icona, colore=ACCENTO, destra=None):
    """Titolo della card con il riquadro dell'icona (come TitoloCard del telefono)."""
    h = QHBoxLayout()
    h.setSpacing(10)
    box = QLabel()
    box.setFixedSize(30, 30)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    c = QColor(colore)
    box.setStyleSheet(f"background:rgba({c.red()},{c.green()},{c.blue()},28); border-radius:9px;")
    box.setPixmap(ic(icona, colore, 16).pixmap(16, 16))
    h.addWidget(box)
    t = QLabel(testo)
    t.setStyleSheet(f"color:{NAVY}; font-size:14.5px; font-weight:800;")
    h.addWidget(t, 1)
    if destra is not None:
        h.addWidget(destra)
    return h


def titolo_sezione(testo):
    l = etichetta(testo.upper(), "titolosezione")
    l.setContentsMargins(6, 10, 0, 2)
    return l


def info_riga(etichetta_, valore, colore=NAVY, grande=False):
    """Riga «etichetta ....... valore» (come InfoRiga del telefono)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 3, 0, 3)
    l = QLabel(etichetta_)
    l.setStyleSheet(f"color:{NAVY if grande else GRIGIO_500}; font-size:{14 if grande else 13}px; "
                    f"font-weight:{800 if grande else 600};")
    h.addWidget(l)
    h.addStretch(1)
    v = QLabel(valore)
    v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    v.setStyleSheet(f"color:{colore}; font-size:{19 if grande else 13.5}px; font-weight:800;")
    v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    v.setWordWrap(True)
    h.addWidget(v, 3)
    return w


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
    return pilla(stato.capitalize(), c, f)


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
    l.setStyleSheet(f"background:{colore}; color:#fff; border-radius:{int(lato * .33)}px; font-weight:800; "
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
    d.testa(None, "Data del preventivo")
    cal = QCalendarWidget()
    cal.setGridVisible(False)
    cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    cal.setStyleSheet("QCalendarWidget QWidget { color:#0f172a; } QCalendarWidget { background:#fff; "
                      "border-radius:12px; }")
    dt = datetime.fromtimestamp(ms_iniziale / 1000)
    cal.setSelectedDate(QDate(dt.year, dt.month, dt.day))
    d.corpo.addWidget(cal)
    esito = {"v": None}

    def ok():
        esito["v"] = cal.selectedDate()
        d.accept()
    cal.activated.connect(lambda _: ok())
    d.pulsanti([("Annulla", "ghost", d.reject), ("Scegli", "accento", ok)])
    d.exec()
    return esito["v"]


# ───────────────────────── pagina di base ─────────────────────────

class Pagina(QWidget):
    """Testata (indietro, titolo, sottotitolo, azioni) e contenuto che scorre; riempi() lo ricostruisce."""

    def __init__(self, ctx, titolo, indietro=False, scorre=True):
        super().__init__()
        self.setObjectName("pagina")
        self.ctx = ctx
        self.sporca = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.testa = QHBoxLayout()
        self.testa.setSpacing(10)
        if indietro:
            self.testa.addWidget(mini("indietro", "Indietro (Esc)", ctx.indietro))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.l_titolo = etichetta(titolo, "titolopagina")
        self.l_titolo.setTextFormat(Qt.TextFormat.PlainText)
        self.l_sotto = etichetta("", "piccolo")
        self.l_sotto.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(self.l_titolo)
        col.addWidget(self.l_sotto)
        self.testa.addLayout(col, 1)
        self.azioni = QHBoxLayout()
        self.azioni.setSpacing(8)
        self.testa.addLayout(self.azioni)
        v.addLayout(self.testa)
        self.sopra = QVBoxLayout()  # sotto la testata, fuori dallo scorrimento (es. ricerca)
        self.sopra.setSpacing(8)
        v.addLayout(self.sopra)
        if scorre:
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            w = QWidget()
            w.setObjectName("pagina")
            self.corpo = QVBoxLayout(w)
            self.corpo.setContentsMargins(2, 2, 10, 16)
            self.corpo.setSpacing(10)
            self.scroll.setWidget(w)
            v.addWidget(self.scroll, 1)
        else:
            self.scroll = None
            self.corpo = QVBoxLayout()
            self.corpo.setSpacing(10)
            v.addLayout(self.corpo, 1)

    def riempi(self):
        pass

    def aggiorna(self):
        barra = self.scroll.verticalScrollBar() if self.scroll else None
        y = barra.value() if barra else 0
        svuota(self.corpo)
        self.riempi()
        if self.scroll:
            self.corpo.addStretch(1)
            QTimer.singleShot(0, lambda: barra.setValue(y))
        self.sporca = False

    def lascia(self):
        """La pagina esce di scena (indietro o cambio di sezione)."""

    def esc(self):
        return False


def casella_ricerca(segnaposto, al_cambio, ritardo=0):
    e = QLineEdit()
    e.setPlaceholderText(segnaposto)
    e.addAction(ic("cerca", GRIGIO_400, 16), QLineEdit.ActionPosition.LeadingPosition)
    e.setClearButtonEnabled(True)
    e.setMinimumHeight(40)
    if ritardo:
        t = QTimer(e, singleShot=True, interval=ritardo)
        t.timeout.connect(lambda: al_cambio(e.text()))
        e.textChanged.connect(lambda _: t.start())
    else:
        e.textChanged.connect(al_cambio)
    return e


def colonne(*larghezze):
    """Due o più colonne affiancate; restituisce (widget, [layout di ogni colonna])."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(16)
    cols = []
    for f in larghezze or (1, 1):
        v = QVBoxLayout()
        v.setSpacing(12)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)
        h.addLayout(v, f)
        cols.append(v)
    return w, cols
