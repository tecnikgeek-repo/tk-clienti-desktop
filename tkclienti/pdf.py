"""PDF del preventivo, uguale a quello dell'app per telefono (pdf_preventivo.dart): A4, intestazione con logo
valigetta, box destinatario, tabella righe a righe alterne, box totali, note, pagamento, piè di pagina.
Pensato per la stampa: niente fondi pieni di colore, solo righe e bordi blu.
Lo stesso disegno va nel file PDF (QPdfWriter) e sulla stampante (QPrinter): si lavora in punti tipografici."""
import os
import re
import sys

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QPen)

from tkclienti.formati import arrotonda, data_lunga, euro, numero
from tkclienti.util import APP_ROOT
from tkclienti.lingua import LINGUA, T, mostra


def nome_file_pdf(p, c):
    """«Preventivo_2026-007_Rossi.pdf»"""
    chi = (c.nome if not c.cognome.strip() else c.cognome).strip().replace(" ", "_")
    pulito = re.sub(r'[\\/:*?"<>|]', "", chi)
    return T("Preventivo_{0}_{1}.pdf", p.numero.replace('/', '-'), pulito)


PAG_W, PAG_H = 595.0, 842.0
MARG_X, MARG_SU, MARG_GIU = 40.0, 36.0, 56.0
CONT_W = PAG_W - 2 * MARG_X

NAVY = QColor("#0F172A")
ACCENTO = QColor("#1D4ED8")
TESTO = QColor("#0F172A")
TESTO2 = QColor("#475569")
TENUE = QColor("#94A3B8")
BORDO = QColor("#E2E8F0")
ZEBRA = QColor("#F8FAFC")

COL1, COL2 = MARG_X + 8, MARG_X + 100
COL3, COL4 = MARG_X + CONT_W - 230, MARG_X + CONT_W - 150
COL5, COL6 = MARG_X + CONT_W - 70, MARG_X + CONT_W - 8

_famiglia = None


def famiglia():
    """Roboto, lo stesso font del PDF del telefono (dagli asset del programma)."""
    global _famiglia
    if _famiglia is None:
        _famiglia = "Arial"
        for base in (getattr(sys, "_MEIPASS", ""), APP_ROOT):
            cartella = os.path.join(base, "assets", "font")
            if os.path.isfile(os.path.join(cartella, "Roboto-Regular.ttf")):
                for f in ("Roboto-Regular.ttf", "Roboto-Bold.ttf"):
                    i = QFontDatabase.addApplicationFont(os.path.join(cartella, f))
                    if i >= 0 and QFontDatabase.applicationFontFamilies(i):
                        _famiglia = QFontDatabase.applicationFontFamilies(i)[0]
                break
    return _famiglia


class Tela:
    """Disegno in punti (595 × 842) con coordinate dall'alto, su qualunque dispositivo."""

    def __init__(self, painter, dispositivo):
        self.p = painter
        self.dpi = dispositivo.logicalDpiY()
        self.disp = dispositivo
        self.p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    def _font(self, dim, bold, spaziatura):
        f = QFont(famiglia())
        if LINGUA == "zh":  # Roboto non ha il cinese: senza, Windows può scegliere un carattere giapponese
            f.setFamilies([famiglia(), "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC"])
        f.setPointSizeF(dim * 72.0 / self.dpi)
        f.setBold(bold)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        if spaziatura:
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spaziatura * dim * 72.0 / self.dpi)
        return f

    def larghezza(self, s, dim, bold=False, spaziatura=0.0):
        return QFontMetricsF(self._font(dim, bold, spaziatura), self.disp).horizontalAdvance(s)

    def testo(self, s, x, y, dim, bold=False, colore=TESTO, a="sx", spaziatura=0.0):
        if not s:
            return
        f = self._font(dim, bold, spaziatura)
        larg = QFontMetricsF(f, self.disp).horizontalAdvance(s)
        x0 = x if a == "sx" else (x - larg if a == "dx" else x - larg / 2)
        self.p.setFont(f)
        self.p.setPen(colore)
        self.p.drawText(QPointF(x0, y), s)

    def linea(self, x1, y1, x2, y2, spessore, colore):
        penna = QPen(colore, spessore)
        penna.setCapStyle(Qt.PenCapStyle.FlatCap)
        self.p.setPen(penna)
        self.p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def rett(self, x, y, w, h, colore):
        self.p.fillRect(QRectF(x, y, w, h), colore)

    def rett_tondo(self, x, y, w, h, r, colore, pieno=True, spessore=1.0):
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
        if pieno:
            self.p.fillPath(path, colore)
        else:
            self.p.strokePath(path, QPen(colore, spessore))

    def logo(self, x, y, lato):
        """Logo valigetta (lo stesso dell'app): quadrato navy, valigetta di cuoio, fibbie dorate."""
        self.rett_tondo(x, y, lato, lato, lato * .18, NAVY)
        s = lato / 108

        def pt(a, b):
            return QPointF(a * s + x, b * s + y)
        m = QPainterPath(pt(38, 40))  # manico
        m.lineTo(pt(38, 33))
        m.cubicTo(pt(38, 29.13), pt(41.13, 26), pt(45, 26))
        m.lineTo(pt(63, 26))
        m.cubicTo(pt(66.87, 26), pt(70, 29.13), pt(70, 33))
        m.lineTo(pt(70, 40))
        m.lineTo(pt(64, 40))
        m.lineTo(pt(64, 33))
        m.cubicTo(pt(64, 32.45), pt(63.55, 32), pt(63, 32))
        m.lineTo(pt(45, 32))
        m.cubicTo(pt(44.45, 32), pt(44, 32.45), pt(44, 33))
        m.lineTo(pt(44, 40))
        m.closeSubpath()
        self.p.fillPath(m, QColor("#7B4A1F"))
        self.rett_tondo(24 * s + x, 40 * s + y, 60 * s, 40 * s, s * 4, QColor("#C9A66B"))  # corpo
        self.rett(28 * s + x, 42 * s + y, 52 * s, 2 * s, QColor("#D8B884"))  # luce
        self.rett(24 * s + x, 57 * s + y, 60 * s, 4 * s, QColor("#8B5A2B"))  # banda
        oro = QColor("#E8B923")
        self.rett_tondo(49 * s + x, 53 * s + y, 11 * s, 14 * s, s, oro)  # lucchetto
        self.rett(53 * s + x, 57 * s + y, 3 * s, 6 * s, QColor("#3B2410"))
        self.rett_tondo(30 * s + x, 55 * s + y, 8 * s, 8 * s, s, oro)  # fibbie
        self.rett_tondo(70 * s + x, 55 * s + y, 8 * s, 8 * s, s, oro)


_CINESE = re.compile("[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _a_capo_cinese(testo, massimo):
    """Il cinese non ha spazi: si va a capo fra un carattere e l'altro (ognuno largo il doppio), mai in mezzo a una
    parola latina e senza cominciare la riga con un segno di punteggiatura."""
    righe = []
    for paragrafo in testo.split("\n"):
        b, larga = "", 0
        for pezzo in re.findall(r"[\x21-\u024f]+|\s+|.", paragrafo):
            n = 2 if _CINESE.match(pezzo) else len(pezzo)
            if b and larga + n > massimo and pezzo not in "，。；：、！？）》”%":
                righe.append(b.rstrip())
                b, larga = "", 0
                if pezzo.isspace():
                    continue
            b, larga = b + pezzo, larga + n
        righe.append(b)
    return righe


def _a_capo(testo, massimo):
    """A capo per numero di caratteri, come l'app (rispetta gli a capo scritti)."""
    if not testo.strip():
        return [""]
    if _CINESE.search(testo):
        return _a_capo_cinese(testo, massimo)
    righe = []
    for paragrafo in testo.split("\n"):
        b = ""
        for parola in paragrafo.split(" "):
            if not b:
                b = parola
            elif len(b) + 1 + len(parola) <= massimo:
                b += " " + parola
            else:
                righe.append(b)
                b = parola
        righe.append(b)
    return righe


def _dettagli(s):
    """Le righe dei dati dell'articolo (Marca, Modello…) sotto la descrizione, in piccolo: si va a capo fra un dato
    e l'altro (mai a metà di «Marca: Bosch», se ci sta in una riga)."""
    if not (s or "").strip():
        return []
    righe, r = [], ""
    for pezzo in s.split(" · "):
        if not r:
            r = pezzo
        elif len(r) + 3 + len(pezzo) <= 36:
            r = f"{r} · {pezzo}"
        else:
            righe += _a_capo(r, 36)
            r = pezzo
    if r:
        righe += _a_capo(r, 36)
    return righe


def _altezza_riga(r, dettagli=""):
    return 14 + len(_a_capo(r.descrizione, 28)) * 12 + len(_dettagli(dettagli)) * 10 + 6


def _intero(v):
    return str(arrotonda(v))


def disegna(dispositivo, p, c, righe, it, nuova_pagina, dettagli=None):
    """Disegna il preventivo su dispositivo (QPdfWriter o QPrinter). nuova_pagina() passa alla pagina dopo.
    dettagli = per ogni riga i dati dell'articolo scelti nelle Impostazioni (Marca, Modello…), '' = niente."""
    dettagli = dettagli or []

    def det(i):
        return dettagli[i] if i < len(dettagli) else ""
    painter = QPainter(dispositivo)
    try:
        # punti tipografici: 1 unità = 1/72 di pollice, origine in alto a sinistra della pagina
        scala = dispositivo.logicalDpiX() / 72.0
        painter.scale(scala, dispositivo.logicalDpiY() / 72.0)
        t = Tela(painter, dispositivo)
        # pagine totali per «PAG. 1 / 2»: stesso calcolo dell'impaginazione qui sotto
        tot_pagine, y_stima = 1, 282.0
        for i, r in enumerate(righe):
            h = _altezza_riga(r, det(i))
            if y_stima + h > PAG_H - MARG_GIU - 200:
                tot_pagine += 1
                y_stima = 130
            y_stima += h
        num_pagina = 1
        y = _testata(t, it, p, ridotta=False)
        y = _destinatario(t, y, c)
        y = _intestazione_tabella(t, y + 18)
        for i, r in enumerate(righe):
            h = _altezza_riga(r, det(i))
            if y + h > PAG_H - MARG_GIU - 200:
                _piede(t, num_pagina, tot_pagine, it)
                num_pagina += 1
                nuova_pagina()
                y = _testata(t, it, p, ridotta=True)
                y = _intestazione_tabella(t, y + 12)
            _riga(t, y, i + 1, r, det(i))
            y += h
        y += 24
        y = _totali(t, y, p, righe)
        if p.note.strip():
            y = _note(t, y + 16, p.note)
        _pagamento(t, y + 12, it)
        _piede(t, num_pagina, tot_pagine, it)
    finally:
        painter.end()


def crea_pdf(p, c, righe, it, percorso, dettagli=None):
    """Scrive il PDF del preventivo in percorso."""
    w = QPdfWriter(percorso)
    w.setResolution(1200)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                QMarginsF(0, 0, 0, 0)))
    w.setTitle(T("Preventivo {0}", p.numero))
    w.setCreator("tk-clienti")
    disegna(w, p, c, righe, it, w.newPage, dettagli)
    return percorso


def stampa(parent, p, c, righe, it, dettagli=None):
    """Finestra di stampa del sistema e poi lo stesso disegno del PDF sulla stampante. Vero se stampato."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    pr.setFullPage(True)
    pr.setDocName(T("Preventivo {0}", p.numero))
    d = QPrintDialog(pr, parent)
    d.setWindowTitle(T("Stampa il preventivo"))
    if d.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    disegna(pr, p, c, righe, it, pr.newPage, dettagli)
    return True


def _testata(t, it, p, ridotta):
    banda = 80.0  # la riga blu sta sotto «N° …» anche nelle pagine seguenti
    t.logo(MARG_X, MARG_SU, 28)
    t.testo(it.ragioneSociale if it.ragioneSociale.strip() else T("La tua attività"), MARG_X + 38, MARG_SU + 13, 13,
            bold=True, spaziatura=.02)
    if not ridotta:
        info = " · ".join(s for s in (it.indirizzo, f"{it.cap} {it.citta} {it.provincia}".strip(),
                                      T("T {0}", it.telefono) if it.telefono.strip() else "", it.email) if s.strip())
        t.testo(info, MARG_X + 38, MARG_SU + 26, 9, colore=TESTO2)
        if it.piva.strip():
            t.testo(T("P.IVA {0}", it.piva), MARG_X + 38, MARG_SU + 38, 9, colore=TESTO2)
    t.testo(T("PREVENTIVO"), PAG_W - MARG_X, MARG_SU + 16, 22, bold=True, colore=NAVY, a="dx", spaziatura=.08)
    t.testo(T("N° {0}", p.numero), PAG_W - MARG_X, MARG_SU + 34, 13, bold=True, colore=ACCENTO, a="dx")
    t.linea(MARG_X, banda, PAG_W - MARG_X, banda, 2, ACCENTO)
    if ridotta:
        return banda + 16
    base = banda + 26
    _blocchetto(t, MARG_X, base, T("DATA EMISSIONE"), data_lunga(p.data))
    _blocchetto(t, MARG_X + 170, base, T("VALIDITÀ"), T("{0} giorni", p.validita))
    _blocchetto(t, MARG_X + 340, base, T("TOTALE"), euro(p.totale), accento=True)
    return base + 46


def _blocchetto(t, x, y, etichetta, valore, accento=False):
    t.testo(etichetta, x, y, 8, bold=True, colore=TENUE, spaziatura=.12)
    t.testo(valore, x, y + 16, 16 if accento else 13, bold=True, colore=ACCENTO if accento else TESTO)


def _destinatario(t, y0, c):
    h = 90.0
    t.rett_tondo(MARG_X, y0, CONT_W, h, 8, ZEBRA)
    t.rett_tondo(MARG_X, y0, CONT_W, h, 8, BORDO, pieno=False)
    t.rett(MARG_X, y0, 3, h, ACCENTO)
    x = MARG_X + 16
    t.testo(T("DESTINATARIO"), x, y0 + 16, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    t.testo(c.nominativo or T("(senza nome)"), x, y0 + 34, 15, bold=True, spaziatura=-.01)
    r = y0 + 50
    for riga in (c.indirizzo_completo,
                 " · ".join(s for s in (T("P.IVA {0}", c.piva) if c.piva.strip() else "",
                                        T("CF {0}", c.codiceFiscale) if c.codiceFiscale.strip() else "") if s),
                 " · ".join(s for s in (c.telefono, c.email) if s.strip())):
        if not riga.strip():
            continue
        t.testo(riga, x, r, 10, colore=TESTO2)
        r += 13
    return y0 + h


def _intestazione_tabella(t, y0):
    h = 22.0

    def titolo(s, x, dx=True):
        t.testo(s, x, y0 + 14, 8.5, bold=True, colore=NAVY, a="dx" if dx else "sx", spaziatura=.12)
    titolo(T("CODICE"), COL1, dx=False)
    titolo(T("DESCRIZIONE"), COL2, dx=False)
    titolo(T("Q.TÀ"), COL3)
    titolo(T("PREZZO"), COL4)
    titolo(T("SC%"), COL5)
    titolo(T("TOTALE"), COL6)
    t.linea(MARG_X, y0 + h, MARG_X + CONT_W, y0 + h, 1.5, ACCENTO)
    return y0 + h


def _riga(t, y0, indice, r, dettagli=""):
    desc = _a_capo(r.descrizione, 28)
    det = _dettagli(dettagli)
    h = float(_altezza_riga(r, dettagli))
    if indice % 2 == 0:
        t.rett(MARG_X, y0, CONT_W, h, ZEBRA)
    t.testo(r.codice, COL1, y0 + 14, 9, bold=True)
    for i, d in enumerate(desc):
        t.testo(d, COL2, y0 + 14 + i * 12, 9, colore=TESTO2)
    for i, d in enumerate(det):
        t.testo(d, COL2, y0 + 14 + len(desc) * 12 + i * 10 - 1, 7.5, colore=TENUE)
    t.testo(f"{numero(r.quantita)} {mostra(r.unitaMisura)}", COL3, y0 + 14, 9, colore=TESTO2, a="dx")
    t.testo(euro(r.prezzoUnitario), COL4, y0 + 14, 9, colore=TESTO2, a="dx")
    t.testo(f"{_intero(r.scontoPercentuale)}%" if r.scontoPercentuale > 0 else "—", COL5, y0 + 14, 9, colore=TESTO2,
            a="dx")
    t.testo(euro(r.totale_riga), COL6, y0 + 14, 9, bold=True, a="dx")
    t.linea(MARG_X, y0 + h, MARG_X + CONT_W, y0 + h, .5, BORDO)


def _totali(t, y0, p, righe):
    larg = 240.0
    x = MARG_X + CONT_W - larg
    y = [y0 + 14]

    def voce(etichetta, valore):
        t.testo(etichetta, x, y[0], 10, colore=TESTO2)
        t.testo(valore, x + larg, y[0], 10, bold=True, a="dx")
    voce(T("Imponibile"), euro(p.totaleImponibile))
    y[0] += 18
    if p.scontoGlobale > 0:
        lordo = sum((r.totale_riga for r in righe), 0.0)
        voce(T("Sconto {0}%", numero(p.scontoGlobale)), f"- {euro(lordo - p.totaleImponibile)}")
        y[0] += 18
    voce(T("IVA {0}%", _intero(p.ivaPercentuale)), euro(p.totaleIva))
    y[0] += 14
    t.linea(x, y[0], x + larg, y[0], 1, BORDO)
    y[0] += 18
    h_tot = 48.0
    t.rett_tondo(x, y[0], larg, h_tot, 6, ACCENTO, pieno=False, spessore=1.5)
    t.testo(T("IMPORTO TOTALE"), x + 14, y[0] + 16, 9, bold=True, colore=ACCENTO, spaziatura=.2)
    t.testo(euro(p.totale), x + larg - 14, y[0] + 38, 20, bold=True, colore=NAVY, a="dx")
    return y[0] + h_tot + 8


def _note(t, y0, note):
    t.testo(T("NOTE"), MARG_X, y0, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    y = y0 + 14
    for l in _a_capo(note, 95):
        t.testo(l, MARG_X, y, 10, colore=TESTO2)
        y += 13
    return y + 4


def _pagamento(t, y0, it):
    if not it.iban.strip():
        return
    t.testo(T("PAGAMENTO"), MARG_X, y0, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    t.testo(T("Bonifico bancario · IBAN {0}", it.iban), MARG_X, y0 + 14, 10, colore=TESTO2)


def _piede(t, pagina, totale, it):
    t.linea(MARG_X, PAG_H - 38, PAG_W - MARG_X, PAG_H - 38, .5, BORDO)
    parti = " · ".join(s for s in (
        it.ragioneSociale,
        " – ".join(s for s in (it.indirizzo, f"{it.cap} {it.citta} {it.provincia}".strip()) if s.strip()),
        T("P.IVA {0}", it.piva) if it.piva.strip() else "") if s.strip())
    t.testo(parti, PAG_W / 2, PAG_H - 22, 8.5, colore=TENUE, a="centro")
    t.testo(it.noteFooter, PAG_W / 2, PAG_H - 10, 8.5, colore=TENUE, a="centro")
    t.testo(T("PAG. {0} / {1}", pagina, totale), PAG_W - MARG_X, PAG_H - 22, 8, bold=True, colore=TENUE, a="dx",
            spaziatura=.1)
