"""PDF dell'accettazione da far firmare, uguale a quello dell'app (creaPdfAccettazione in pdf_preventivo.dart):
intestazione dell'attività, cliente, i suoi dati (la vettura), il problema riferito, i lavori da fare con le righe
vuote da riempire a penna (ricambi, prezzi), il totale in bianco e lo spazio per data e firma.
Stessa grafica e stesso disegno del preventivo, sul file PDF e sulla stampante."""
import re
from datetime import datetime

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

from tkclienti.formati import data_lunga
from tkclienti.pdf import (ACCENTO, BORDO, CONT_W, MARG_GIU, MARG_SU, MARG_X, NAVY, PAG_H, PAG_W, TENUE, TESTO,
                           TESTO2, Tela, _a_capo, _piede, ZEBRA)


def nome_file_accettazione(c, data):
    """«Accettazione_2026-12-12_Rossi.pdf» (in tk-note lo stesso nome dello stesso giorno si aggiorna)."""
    chi = (c.nome if not c.cognome.strip() else c.cognome).strip().replace(" ", "_")
    pulito = re.sub(r'[\\/:*?"<>|]', "", chi)
    return f"Accettazione_{data:%Y-%m-%d}_{pulito}.pdf"


def _ms(data):
    return int(data.timestamp() * 1000)


def _testata(t, it, data, ridotta=False):
    banda = 80.0
    t.logo(MARG_X, MARG_SU, 28)
    t.testo(it.ragioneSociale if it.ragioneSociale.strip() else "La tua attività", MARG_X + 38, MARG_SU + 13, 13,
            bold=True, spaziatura=.02)
    if not ridotta:
        info = " · ".join(s for s in (it.indirizzo, f"{it.cap} {it.citta} {it.provincia}".strip(),
                                      f"T {it.telefono}" if it.telefono.strip() else "", it.email) if s.strip())
        t.testo(info, MARG_X + 38, MARG_SU + 26, 9, colore=TESTO2)
        if it.piva.strip():
            t.testo(f"P.IVA {it.piva}", MARG_X + 38, MARG_SU + 38, 9, colore=TESTO2)
    t.testo("ACCETTAZIONE", PAG_W - MARG_X, MARG_SU + 16, 22, bold=True, colore=NAVY, a="dx", spaziatura=.08)
    t.testo(data_lunga(_ms(data)), PAG_W - MARG_X, MARG_SU + 34, 13, bold=True, colore=ACCENTO, a="dx")
    t.linea(MARG_X, banda, PAG_W - MARG_X, banda, 2, ACCENTO)
    return banda + (16 if ridotta else 22)


def _cliente(t, y0, c):
    h = 90.0
    t.rett_tondo(MARG_X, y0, CONT_W, h, 8, ZEBRA)
    t.rett_tondo(MARG_X, y0, CONT_W, h, 8, BORDO, pieno=False)
    t.rett(MARG_X, y0, 3, h, ACCENTO)
    x = MARG_X + 16
    t.testo("CLIENTE", x, y0 + 16, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    t.testo(c.nominativo or "(senza nome)", x, y0 + 34, 15, bold=True, spaziatura=-.01)
    r = y0 + 50
    for riga in (c.indirizzo_completo,
                 " · ".join(s for s in (f"P.IVA {c.piva}" if c.piva.strip() else "",
                                        f"CF {c.codiceFiscale}" if c.codiceFiscale.strip() else "") if s),
                 " · ".join(s for s in (c.telefono, c.email) if s.strip())):
        if not riga.strip():
            continue
        t.testo(riga, x, r, 10, colore=TESTO2)
        r += 13
    return y0 + h


# colonne della tabella dei lavori: descrizione larga, poi quantità, prezzo, importo (vuote, da scrivere)
LAV_Q, LAV_P, LAV_I = MARG_X + 300.0, MARG_X + 360.0, MARG_X + 440.0


def _testa_lavori(t, y0):
    h = 22.0
    for s, x in (("DESCRIZIONE", MARG_X + 8), ("Q.TÀ", LAV_Q + 8), ("PREZZO", LAV_P + 8), ("IMPORTO", LAV_I + 8)):
        t.testo(s, x, y0 + 14, 8.5, bold=True, colore=NAVY, spaziatura=.12)
    t.linea(MARG_X, y0 + h, MARG_X + CONT_W, y0 + h, 1.5, ACCENTO)
    return y0 + h


def _riga_lavori(t, y0, h):
    for x in (LAV_Q, LAV_P, LAV_I):
        t.linea(x, y0, x, y0 + h, .5, BORDO)
    t.linea(MARG_X, y0 + h, MARG_X + CONT_W, y0 + h, .5, BORDO)


class _Finta:
    """Tela che non disegna: serve a contare le pagine (per «PAG. 1 / 2») con gli stessi conti del disegno."""
    def __getattr__(self, _):
        return lambda *a, **k: None


def _foglio(t, c, dati, problema, lavori, it, data, titolo_dati, nuova):
    """Il foglio da riempire a penna; nuova() passa alla pagina dopo e torna la y sotto la testata ridotta."""
    compilati = [d for d in dati if d.valore.strip()]
    y = _testata(t, it, data)
    y = _cliente(t, y, c)
    if compilati:
        y += 22
        t.testo(titolo_dati.upper(), MARG_X, y, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
        y += 8
        larg = CONT_W / 2
        for i in range(0, len(compilati), 2):
            for k in range(2):
                if i + k >= len(compilati):
                    break
                d = compilati[i + k]
                x = MARG_X + k * larg
                t.testo(d.nome.upper(), x, y + 14, 7.5, bold=True, colore=TENUE, spaziatura=.1)
                t.testo(d.valore.strip(), x, y + 29, 12, bold=True)
            y += 36
    # il problema che racconta il cliente; vuoto = spazio per scriverlo a mano
    y += 22
    t.testo("PROBLEMA RIFERITO DAL CLIENTE", MARG_X, y, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    y += 8
    righe_p = [x for r in problema.strip().split("\n") if r.strip() for x in _a_capo(r.strip(), 95)]
    hp = max(54.0, 12 + len(righe_p) * 13.0 + 8)
    t.rett_tondo(MARG_X, y, CONT_W, hp, 4, BORDO, pieno=False, spessore=1)
    for i, r in enumerate(righe_p):
        t.testo(r, MARG_X + 10, y + 18 + i * 13, 10)
    y += hp + 24
    # lavori e ricambi: i lavori da fare, poi righe vuote da riempire a penna (ricambi, ore, prezzi)
    t.testo("LAVORI E RICAMBI", MARG_X, y, 8.5, bold=True, colore=ACCENTO, spaziatura=.15)
    y = _testa_lavori(t, y + 4)
    fondo = PAG_H - MARG_GIU - 140  # sotto: totale e firma
    for l in (l.strip() for l in lavori if l.strip()):
        righe = _a_capo(l, 52)
        h = max(22.0, 10 + len(righe) * 12.0 + 6)
        if y + h > PAG_H - MARG_GIU - 20:
            y = _testa_lavori(t, nuova())
        _riga_lavori(t, y, h)
        for i, r in enumerate(righe):
            t.testo(r, MARG_X + 8, y + 15 + i * 12, 10)
        y += h
    # almeno tre righe vuote prima del totale: se non ci stanno, si continua su un'altra pagina
    if y + 3 * 22 > fondo:
        y = _testa_lavori(t, nuova())
    while y + 22 <= fondo:
        _riga_lavori(t, y, 22)
        y += 22
    # il totale resta in bianco: si scrive a penna quando il lavoro è finito
    larg = 200.0
    t.rett_tondo(PAG_W - MARG_X - larg, y + 14, larg, 34, 6, NAVY, pieno=False, spessore=1.2)
    t.testo("TOTALE", PAG_W - MARG_X - larg + 14, y + 35, 11, bold=True, colore=NAVY, spaziatura=.12)
    yf = PAG_H - MARG_GIU - 40
    t.testo("DATA", MARG_X, yf - 22, 8, bold=True, colore=TENUE, spaziatura=.12)
    t.testo(data_lunga(_ms(data)), MARG_X, yf, 11, bold=True, colore=TESTO)
    t.linea(MARG_X, yf + 6, MARG_X + 170, yf + 6, .8, TESTO2)
    xf = PAG_W - MARG_X - 230
    t.testo("FIRMA DEL CLIENTE PER ACCETTAZIONE", xf, yf - 22, 8, bold=True, colore=TENUE, spaziatura=.12)
    t.linea(xf, yf + 6, PAG_W - MARG_X, yf + 6, .8, TESTO2)


def disegna(dispositivo, c, dati, lavori, it, data, titolo_dati, nuova_pagina, problema=""):
    """Disegna l'accettazione su dispositivo (QPdfWriter o QPrinter); nuova_pagina() passa alla pagina dopo."""
    conta = [1]

    def nuova_finta():
        conta[0] += 1
        return 80 + 16
    _foglio(_Finta(), c, dati, problema, lavori, it, data, titolo_dati, nuova_finta)
    tot = conta[0]

    painter = QPainter(dispositivo)
    try:
        painter.scale(dispositivo.logicalDpiX() / 72.0, dispositivo.logicalDpiY() / 72.0)
        t = Tela(painter, dispositivo)
        pagina = [1]

        def nuova():
            _piede(t, pagina[0], tot, it)
            pagina[0] += 1
            nuova_pagina()
            return _testata(t, it, data, ridotta=True)
        _foglio(t, c, dati, problema, lavori, it, data, titolo_dati, nuova)
        _piede(t, pagina[0], tot, it)
    finally:
        painter.end()


def crea_pdf(c, dati, lavori, it, percorso, data=None, titolo_dati="Altri dati", problema=""):
    data = data or datetime.now()
    w = QPdfWriter(percorso)
    w.setResolution(1200)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                QMarginsF(0, 0, 0, 0)))
    w.setTitle(f"Accettazione {c.nominativo}")
    w.setCreator("tk-clienti")
    disegna(w, c, dati, lavori, it, data, titolo_dati, w.newPage, problema)
    return percorso


def stampa(parent, c, dati, lavori, it, data=None, titolo_dati="Altri dati", problema=""):
    """Finestra di stampa del sistema e poi lo stesso disegno del PDF. Vero se stampato."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    data = data or datetime.now()
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    pr.setFullPage(True)
    pr.setDocName(f"Accettazione {c.nominativo}")
    d = QPrintDialog(pr, parent)
    d.setWindowTitle("Stampa l'accettazione")
    if d.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    disegna(pr, c, dati, lavori, it, data, titolo_dati, pr.newPage, problema)
    return True
