"""Preventivi: elenco, dettaglio con PDF (salva, apri, WhatsApp, email, stampa), stato e commissione agente, e il
modulo (cliente, data, righe dal listino o a mano, sconto, IVA, note). Come l'app per telefono."""
import os
import tempfile
from datetime import datetime

from PySide6.QtCore import QMimeData, Qt, QTimer, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from tkclienti import ACCENTO, ACCENTO_SCURO
from tkclienti.campi_listino import campi_scelti
from tkclienti.comuni import (ROSSO_CHIARO, VERDE, VERDE_SCURO, Campo, Pagina, apri_url, avatar, card,
                              casella_ricerca, codice_articolo, colonne, griglia_campi, info_riga, nota_ambra,
                              nome_stato, pilla_stato, scegli_data, titolo_card)
from tkclienti.formati import data, euro, leggi_numero, numero, per_campo, percentuale
from tkclienti.grafica import (GRIGIO_300, GRIGIO_500, NAVY, ROSSO, StatoVuoto, TkDialog, avviso, conferma, ic, mini,
                               pulsante, scegli)
from tkclienti.modelli import (BASE_TOTALE, STATI_PREVENTIVO, Preventivo, RigaPreventivo, calcola_totali,
                               commissione_preventivo, percentuale_effettiva)
from tkclienti.pagine_clienti import riga_preventivo
from tkclienti.util import apri_percorso, cartella_documenti_utente
from tkclienti.lingua import LINGUA, T, mostra


# ───────────────────────── elenco ─────────────────────────

class PaginaPreventivi(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Preventivi"))
        self.cerca = ""
        self.azioni.addWidget(pulsante(T("Nuovo preventivo"), lambda: ctx.nuovo_preventivo(), "preventivo+", "accento",
                                       "#ffffff"))
        self.ricerca = casella_ricerca(T("Cerca per numero o cliente…"), self._cambia)
        self.sopra.addWidget(self.ricerca)

    def _cambia(self, t):
        self.cerca = t
        self.aggiorna()

    def cerca_dentro(self):
        self.ricerca.setFocus()
        self.ricerca.selectAll()
        return True

    def riempi(self):
        a = self.ctx.archivio
        t = self.cerca.strip().lower()
        lista = [p for p in a.preventivi if not t or t in p.numero.lower() or t in a.nome_cliente(p.clienteId).lower()]
        self.l_sotto.setText(T("{0} preventivi · {1}", len(lista), euro(sum(p.totale for p in lista))))
        if not lista:
            self.corpo.addWidget(StatoVuoto("preventivo", T("Nessun preventivo"), T("Premi «Nuovo preventivo» per fare il "
                                                                               "primo")) if not a.preventivi else
                                 StatoVuoto("cerca", T("Nessun risultato"), T("Cambia la ricerca")))
            return
        w, cols = colonne(1, 1)
        for i, p in enumerate(lista[:400]):
            cols[i % 2].addWidget(riga_preventivo(self.ctx, p))
        self.corpo.addWidget(w)


# ───────────────────────── dettaglio ─────────────────────────

def cartella_pdf():
    d = os.path.join(tempfile.gettempdir(), "tk-clienti-preventivi")
    os.makedirs(d, exist_ok=True)
    return d


def copia_file_negli_appunti(percorso):
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(percorso)])
    QGuiApplication.clipboard().setMimeData(m)


class PaginaPreventivo(Pagina):
    def __init__(self, ctx, pid):
        super().__init__(ctx, T("Preventivo"), indietro=True)
        self.pid = pid
        self.azioni.addWidget(pulsante(T("Modifica"), lambda: ctx.modifica_preventivo(pid), "modifica", ""))
        self.azioni.addWidget(pulsante(T("Elimina"), self._elimina, "cestino", "", ROSSO))

    def _dati(self):
        """(preventivo, righe, cliente) o None."""
        pr = self.ctx.archivio.preventivo_con_righe(self.pid)
        if pr is None:
            return None
        return pr[0], pr[1], self.ctx.archivio.cliente(pr[0].clienteId)

    def _dettagli(self, righe):
        """Sotto la descrizione di ogni riga i dati dell'articolo scelti nelle Impostazioni (Marca, Modello…)."""
        from tkclienti.campi_listino import campi_scelti, dettagli_pdf_articolo
        scelti = campi_scelti(self.ctx.impostazioni.campi_listino)
        out = []
        for r in righe:
            a = self.ctx.archivio.articolo(r.articoloId) if r.articoloId else None
            out.append(dettagli_pdf_articolo(a, scelti) if a is not None else "")
        return out

    def pdf(self, cartella=None, percorso=None):
        """Crea il PDF (nella cartella temporanea se non si dice dove) e ne restituisce il percorso."""
        d = self._dati()
        if d is None:
            return None
        p, righe, c = d
        if c is None:
            avviso(self.ctx.finestra, T("Il cliente di questo preventivo non c'è più."), tipo="avviso")
            return None
        from tkclienti.pdf import crea_pdf, nome_file_pdf
        percorso = percorso or os.path.join(cartella or cartella_pdf(), nome_file_pdf(p, c))
        try:
            return crea_pdf(p, c, righe, self.ctx.impostazioni.intestazione, percorso, self._dettagli(righe))
        except Exception as e:  # noqa: BLE001
            self.ctx.scrivi_log(f"PDF: {e!r}")
            avviso(self.ctx.finestra, T("PDF non creato: controlla che il file non sia aperto in un altro programma."),
                   tipo="avviso")
            return None

    def _salva_pdf(self):
        d = self._dati()
        if d is None or d[2] is None:
            return
        from tkclienti.pdf import nome_file_pdf
        dove = self.ctx.impostazioni.value("cartella_pdf", "") or cartella_documenti_utente()
        percorso, _ = QFileDialog.getSaveFileName(self.ctx.finestra, T("Salva il PDF del preventivo"),
                                                  os.path.join(dove, nome_file_pdf(d[0], d[2])), T("PDF (*.pdf)"))
        if not percorso:
            return
        if not percorso.lower().endswith(".pdf"):
            percorso += ".pdf"
        if self.pdf(percorso=percorso):
            self.ctx.impostazioni.setValue("cartella_pdf", os.path.dirname(percorso))
            self.ctx.avvisa(T("PDF salvato: {0}", os.path.basename(percorso)), (T("Apri"), lambda: apri_percorso(percorso)))

    def _apri_pdf(self):
        percorso = self.pdf()
        if percorso and not apri_percorso(percorso):
            avviso(self.ctx.finestra, T("Non trovo un programma per aprire i PDF su questo computer."), tipo="avviso")

    def _whatsapp(self):
        d = self._dati()
        percorso = self.pdf()
        if not percorso:
            return
        from tkclienti.coppia import numero_whatsapp
        p, _, c = d
        copia_file_negli_appunti(percorso)
        testo = QUrl.toPercentEncoding(T("Buongiorno, in allegato il preventivo {0}.", p.numero)).data().decode()
        tel = numero_whatsapp(c.telefono)
        apri_url(f"https://api.whatsapp.com/send?{f'phone={tel}&' if tel else ''}text={testo}")
        avviso(self.ctx.finestra, T("Si apre la chat di WhatsApp. Il PDF è già copiato: nella chat premi Ctrl+V "
                                  "(sul Mac Cmd+V) per allegarlo, poi invia."), T("PDF pronto da incollare"), "ok")

    def _email(self):
        d = self._dati()
        percorso = self.pdf()
        if not percorso:
            return
        p, _, c = d
        saluto = c.nome.strip() or c.nominativo
        q = QUrl.toPercentEncoding
        corpo = q(T("Buongiorno {0},\n\nin allegato il preventivo richiesto.\n\nCordiali saluti", saluto)).data().decode()
        copia_file_negli_appunti(percorso)
        apri_url(f"mailto:{c.email}?subject={q(T('Preventivo {0}', p.numero)).data().decode()}&body={corpo}")
        avviso(self.ctx.finestra, T("Si apre il programma della posta. Il PDF è già copiato: nel messaggio premi "
                                  "Ctrl+V (sul Mac Cmd+V) per allegarlo, poi invia."), T("PDF pronto da incollare"), "ok")

    def _stampa(self):
        d = self._dati()
        if d is None or d[2] is None:
            return
        from tkclienti.pdf import stampa
        try:
            if stampa(self.ctx.finestra, d[0], d[2], d[1], self.ctx.impostazioni.intestazione, self._dettagli(d[1])):
                self.ctx.avvisa(T("Preventivo mandato alla stampante"))
        except Exception as e:  # noqa: BLE001
            self.ctx.scrivi_log(f"stampa: {e!r}")
            avviso(self.ctx.finestra, T("Stampa non riuscita: controlla la stampante e riprova."), tipo="avviso")

    def _cambia_stato(self, p):
        nuovo = scegli(self.ctx.finestra, T("Stato del preventivo"),
                       [(s, "spunta" if s == p.stato else "preventivo", nome_stato(s)) for s in STATI_PREVENTIVO],
                       p.stato)
        if nuovo and nuovo != p.stato:
            self.ctx.archivio.cambia_stato(p, nuovo)

    def _elimina(self):
        d = self._dati()
        if d is None:
            return
        if not conferma(self.ctx.finestra, T("Eliminare il preventivo?"),
                        T("Il preventivo N° {0} sparisce. Non si può annullare.", d[0].numero), tipo="cestino"):
            return
        self.ctx.archivio.elimina_preventivo(d[0])
        self.ctx.indietro()

    def riempi(self):
        d = self._dati()
        if d is None:
            self.l_titolo.setText(T("Preventivo eliminato"))
            self.l_sotto.setText("")
            return
        p, righe, c = d
        a, imp = self.ctx.archivio, self.ctx.impostazioni
        self.l_titolo.setText(T("Preventivo {0}", p.numero))
        self.l_sotto.setText(a.nome_cliente(p.clienteId))
        cfg = imp.commissione
        perc = percentuale_effettiva(c.commissionePerc if c else -1, cfg)
        comm = commissione_preventivo(p, c.commissionePerc if c else -1, cfg)
        w, (c1, c2) = colonne(6, 5)

        stato = QPushButton()
        stato.setCursor(Qt.CursorShape.PointingHandCursor)
        stato.setStyleSheet("QPushButton { background:transparent; border:0; padding:0; min-height:24px; }")
        sh = QHBoxLayout(stato)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(2)
        sh.addWidget(pilla_stato(p.stato))
        fr = QLabel()
        fr.setPixmap(ic("giu", "#94a3b8", 16).pixmap(16, 16))
        sh.addWidget(fr)
        stato.setToolTip(T("Cambia lo stato"))
        stato.setFixedWidth(130)
        stato.clicked.connect(lambda: self._cambia_stato(p))
        k, v = card()
        v.addLayout(titolo_card(T("Riepilogo"), "preventivo", destra=stato))
        v.addWidget(info_riga(T("Numero"), p.numero))
        v.addWidget(info_riga(T("Data"), data(p.data)))
        v.addWidget(info_riga(T("Validità"), T("{0} giorni", p.validita)))
        c1.addWidget(k)
        if c is not None:
            k, v = card(cliccabile=True)
            h = QHBoxLayout()
            h.setSpacing(12)
            h.addWidget(avatar(c.nominativo))
            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(c.nominativo or T("(senza nome)"))
            t.setObjectName("nome")
            col.addWidget(t)
            if f"{c.telefono} {c.email}".strip():
                s = QLabel(" · ".join(x for x in (c.telefono, c.email) if x.strip()))
                s.setObjectName("piccolo")
                col.addWidget(s)
            h.addLayout(col, 1)
            fr = QLabel()
            fr.setPixmap(ic("avanti", GRIGIO_300, 18).pixmap(18, 18))
            h.addWidget(fr)
            v.addLayout(h)
            k.clic.connect(lambda: self.ctx.apri_cliente(c.id))
            c1.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(T("Righe ({0})", len(righe)), "lista"))
        for i, r in enumerate(righe):
            if i:
                sep = QWidget()
                sep.setFixedHeight(1)
                sep.setStyleSheet("background:#e2e8f0;")
                v.addWidget(sep)
            v.addWidget(_riga_vista(r))
        c1.addWidget(k)
        if p.note.strip():
            k, v = card()
            v.addLayout(titolo_card(T("Note"), "nota"))
            l = QLabel(p.note)
            l.setWordWrap(True)
            l.setTextFormat(Qt.TextFormat.PlainText)
            l.setStyleSheet(f"color:{NAVY}; font-size:13.5px;")
            v.addWidget(l)
            c1.addWidget(k)

        k, v = card()
        v.addWidget(info_riga(T("Imponibile"), euro(p.totaleImponibile)))
        if p.scontoGlobale > 0:
            v.addWidget(info_riga(T("Sconto applicato"), f"{percentuale(p.scontoGlobale)}%"))
        v.addWidget(info_riga(T("IVA {0}%", percentuale(p.ivaPercentuale)), euro(p.totaleIva)))
        sep = QWidget()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background:#e2e8f0;")
        v.addWidget(sep)
        v.addWidget(info_riga(T("TOTALE"), euro(p.totale), ACCENTO_SCURO, grande=True))
        c2.addWidget(k)
        if perc > 0 or p.commissionePerc >= 0:
            k, v = card()
            v.addLayout(titolo_card(T("Commissione agente"), "percentuale", VERDE))
            base = T("sul totale") if cfg.base_calcolo == BASE_TOTALE else T("sull'imponibile")
            v.addWidget(info_riga(T("Percentuale"), f"{percentuale(perc)}% {base}"))
            v.addWidget(info_riga(T("COMMISSIONE"), euro(comm), VERDE_SCURO, grande=True))
            if p.commissionePerc < 0:
                v.addWidget(nota_ambra(T("Questo preventivo era stato fatto prima di impostare le commissioni.")))
            elif abs(p.commissionePerc - perc) > 0.001:
                v.addWidget(nota_ambra(T("Preventivo fatto con commissione {0}%. Qui è ricalcolata con la percentuale attuale ({1}%).", percentuale(p.commissionePerc), percentuale(perc))))
            c2.addWidget(k)

        k, v = card()
        v.addLayout(titolo_card(T("Manda o stampa"), "condividi"))
        b = pulsante(T("Salva il PDF…"), self._salva_pdf, "salva", "accento", "#ffffff")
        v.addWidget(b)
        r1 = QHBoxLayout()
        r1.setSpacing(8)
        for testo, icona, colore, f in ((T("Chat"), "chat", "#128C4A", self._whatsapp), (T("Email"), "posta", NAVY, self._email),
                                        (T("Stampa"), "stampa", NAVY, self._stampa), (T("Apri"), "pdf", ROSSO, self._apri_pdf)):
            x = pulsante(testo, f, icona, "", colore)
            r1.addWidget(x, 1)
        v.addLayout(r1)
        from tkclienti import coppia
        r2 = QHBoxLayout()
        r2.setSpacing(8)
        r2.addWidget(pulsante(T("PDF in tk-note"), lambda: coppia.manda_pdf_a_tk_note(self.ctx, self.pdf, c),
                              "cartella", "", ACCENTO), 1)
        r2.addWidget(pulsante(T("Conto in tk-note"), lambda: coppia.manda_conto_a_tk_note(self.ctx, p, c, self.pdf),
                              "euro", "", "#ea580c"), 1)
        if c is not None:
            v.addLayout(r2)
        c2.addWidget(k)
        self.corpo.addWidget(w)


def _riga_vista(r):
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 2, 0, 2)
    v.setSpacing(4)
    h = QHBoxLayout()
    h.setSpacing(8)
    if r.codice.strip():
        h.addWidget(codice_articolo(r.codice), 0, Qt.AlignmentFlag.AlignTop)
    t = QLabel(r.descrizione)
    t.setWordWrap(True)
    t.setTextFormat(Qt.TextFormat.PlainText)
    t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700;")
    h.addWidget(t, 1)
    v.addLayout(h)
    h2 = QHBoxLayout()
    s = QLabel(f"{numero(r.quantita)} {mostra(r.unitaMisura)} × {euro(r.prezzoUnitario)}"
               f"{f' − {percentuale(r.scontoPercentuale)}%' if r.scontoPercentuale > 0 else ''}")
    s.setObjectName("piccolo")
    h2.addWidget(s, 1)
    tot = QLabel(euro(r.totale_riga))
    tot.setStyleSheet(f"color:{ACCENTO_SCURO}; font-size:13.5px; font-weight:800;")
    h2.addWidget(tot)
    v.addLayout(h2)
    return w


# ───────────────────────── modulo ─────────────────────────

def iva_predefinita(archivio):
    """L'IVA di un preventivo nuovo: 22 in italiano, come sul telefono; nelle altre lingue quella dell'ultimo
    preventivo, altrimenti l'aliquota ordinaria più comune dove si parla quella lingua (si può sempre cambiare)."""
    if LINGUA == "it":
        return 22.0
    if archivio.preventivi:
        return max(archivio.preventivi, key=lambda p: p.data).ivaPercentuale
    return {"en": 20.0, "fr": 20.0, "es": 21.0, "ru": 22.0, "zh": 13.0}[LINGUA]


class _EditorRiga(QWidget):
    """Una riga del preventivo con quantità, prezzo e sconto modificabili."""

    def __init__(self, r, al_cambio, al_togli):
        super().__init__()
        self.r = r
        self.al_cambio = al_cambio
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(6)
        h = QHBoxLayout()
        h.setSpacing(8)
        if r.codice.strip():
            h.addWidget(codice_articolo(r.codice), 0, Qt.AlignmentFlag.AlignTop)
        t = QLabel(r.descrizione)
        t.setWordWrap(True)
        t.setTextFormat(Qt.TextFormat.PlainText)
        t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700;")
        h.addWidget(t, 1)
        h.addWidget(mini("cestino", T("Togli la riga"), al_togli, ROSSO))
        v.addLayout(h)
        g = QHBoxLayout()
        g.setSpacing(8)
        self.qta = Campo(T("Q.tà"), per_campo(r.quantita), numeri=True)
        self.prezzo = Campo(T("Prezzo €"), per_campo(r.prezzoUnitario), numeri=True)
        self.sconto = Campo(T("Sc. %"), per_campo(r.scontoPercentuale) if r.scontoPercentuale > 0 else "", numeri=True)
        for c, f in ((self.qta, 8), (self.prezzo, 11), (self.sconto, 8)):
            c.cambiato.connect(self._cambio)
            g.addWidget(c, f)
        self.l_tot = QLabel()
        self.l_tot.setMinimumWidth(120)
        self.l_tot.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.l_tot.setStyleSheet(f"color:{ACCENTO_SCURO}; font-size:14px; font-weight:800; padding-top:16px;")
        g.addWidget(self.l_tot, 6)
        v.addLayout(g)
        self.leggi()

    def leggi(self):
        q = leggi_numero(self.qta.testo())
        self.r.quantita = q if q > 0 else 1.0
        self.r.prezzoUnitario = leggi_numero(self.prezzo.testo())
        self.r.scontoPercentuale = leggi_numero(self.sconto.testo())
        self.l_tot.setText(euro(self.r.totale_riga))

    def _cambio(self, _=None):
        self.leggi()
        self.al_cambio()


class PaginaModuloPreventivo(Pagina):
    def __init__(self, ctx, preventivo_id=0, cliente_id=0):
        self.nuovo = preventivo_id == 0
        super().__init__(ctx, T("Nuovo preventivo"), indietro=True)
        a = ctx.archivio
        self.testa_p = Preventivo()
        self.righe = []
        self.cliente = None
        if not self.nuovo:
            pr = a.preventivo_con_righe(preventivo_id)
            if pr is not None:
                self.testa_p = pr[0].copia()
                self.righe = [r.copia() for r in pr[1]]
                self.cliente = a.cliente(self.testa_p.clienteId)
                self.l_titolo.setText(T("Modifica {0}", self.testa_p.numero))
        elif cliente_id > 0:
            self.cliente = a.cliente(cliente_id)
            self.testa_p.clienteId = cliente_id
        self.b_salva = pulsante(T("Salva preventivo"), self._salva, "spunta", "accento", "#ffffff")
        self.azioni.addWidget(self.b_salva)
        # il prossimo numero già scritto: si può cambiare (es. per continuare la numerazione di prima)
        self.numero = Campo(T("Numero"), self.testa_p.numero if not self.nuovo else a.genera_numero(),
                            suggerimento=T("Es. 2026-001"))
        self.numero.cambiato.connect(lambda _: self.numero.errore(""))
        self.iva = Campo(T("IVA %"), per_campo(self.testa_p.ivaPercentuale if not self.nuovo else iva_predefinita(a)), numeri=True)
        self.sconto = Campo(T("Sconto %"), per_campo(self.testa_p.scontoGlobale) if not self.nuovo else "0", numeri=True)
        self.note = Campo(T("Note"), self.testa_p.note, righe=3, suggerimento=T("Condizioni di pagamento, tempi di "
                                                                           "consegna…"))
        self.iva.cambiato.connect(lambda _: self._totali())
        self.sconto.cambiato.connect(lambda _: self._totali())
        self._costruisci()

    def aggiorna(self):
        pass  # costruito una volta: non si perde quello che si sta scrivendo

    def _costruisci(self):
        w, (c1, c2) = colonne(7, 4)
        self.k_cliente, v = card(cliccabile=True)
        self.h_cliente = QHBoxLayout()
        v.addLayout(self.h_cliente)
        self.k_cliente.clic.connect(self._scegli_cliente)
        c1.addWidget(self.k_cliente)
        k, v = card()
        v.addLayout(titolo_card(T("Numero del preventivo"), "numero"))
        v.addWidget(self.numero)
        c1.addWidget(k)
        self.k_data, v = card(cliccabile=True)
        self.h_data = QHBoxLayout()
        v.addLayout(self.h_data)
        self.k_data.clic.connect(self._scegli_data)
        c1.addWidget(self.k_data)
        k, self.v_righe = card()
        self.titolo_righe = QHBoxLayout()
        self.v_righe.addLayout(self.titolo_righe)
        self.box_righe = QVBoxLayout()
        self.box_righe.setSpacing(4)
        self.v_righe.addLayout(self.box_righe)
        c1.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(T("Note del preventivo"), "nota"))
        v.addWidget(self.note)
        c1.addWidget(k)

        k, v = card()
        v.addLayout(titolo_card(T("Totali"), "euro"))
        v.addWidget(griglia_campi([self.sconto, self.iva]))
        self.box_tot = QVBoxLayout()
        self.box_tot.setSpacing(0)
        v.addLayout(self.box_tot)
        c2.addWidget(k)
        self.l_manca = QLabel()
        self.l_manca.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.l_manca.setStyleSheet(f"color:{GRIGIO_500}; font-weight:700;")
        c2.addWidget(self.l_manca)
        b = pulsante(T("Salva preventivo"), self._salva, "spunta", "accento", "#ffffff")
        b.setMinimumHeight(46)
        self.b_salva2 = b
        c2.addWidget(b)
        self.corpo.addWidget(w)
        self.corpo.addStretch(1)
        self._mostra_cliente()
        self._mostra_data()
        self._mostra_righe()

    def _mostra_cliente(self):
        from tkclienti.comuni import svuota
        svuota(self.h_cliente)
        c = self.cliente
        self.h_cliente.setSpacing(12)
        if c is None:
            box = QLabel()
            box.setFixedSize(42, 42)
            box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            box.setStyleSheet(f"background:{ROSSO_CHIARO}; border-radius:14px;")
            box.setPixmap(ic("cerca", ROSSO, 20).pixmap(20, 20))
            self.h_cliente.addWidget(box)
        else:
            self.h_cliente.addWidget(avatar(c.nominativo))
        col = QVBoxLayout()
        col.setSpacing(1)
        l = QLabel(T("CLIENTE"))
        l.setObjectName("titolosezione")
        col.addWidget(l)
        n = QLabel(T("Scegli il cliente") if c is None else (c.nominativo or T("(senza nome)")))
        n.setStyleSheet(f"color:{ROSSO if c is None else NAVY}; font-size:15.5px; font-weight:800;")
        col.addWidget(n)
        if c is not None:
            for t in (c.indirizzo_completo, T("P.IVA {0}", c.piva) if c.piva else ""):
                if t:
                    x = QLabel(t)
                    x.setObjectName("piccolo")
                    col.addWidget(x)
        self.h_cliente.addLayout(col, 1)
        a = QLabel(T("Cerca") if c is None else T("Cambia"))
        a.setStyleSheet(f"color:{ACCENTO}; font-size:13px; font-weight:800;")
        self.h_cliente.addWidget(a)
        self._totali()

    def _mostra_data(self):
        from tkclienti.comuni import svuota
        from tkclienti.grafica import riquadro_icona
        svuota(self.h_data)
        self.h_data.setSpacing(12)
        self.h_data.addWidget(riquadro_icona("calendario", ACCENTO_SCURO, 42))
        col = QVBoxLayout()
        col.setSpacing(1)
        l = QLabel(T("DATA DEL PREVENTIVO"))
        l.setObjectName("titolosezione")
        col.addWidget(l)
        n = QLabel(data(self.testa_p.data))
        n.setStyleSheet(f"color:{NAVY}; font-size:15.5px; font-weight:800;")
        col.addWidget(n)
        self.h_data.addLayout(col, 1)
        a = QLabel(T("Cambia"))
        a.setStyleSheet(f"color:{ACCENTO}; font-size:13px; font-weight:800;")
        self.h_data.addWidget(a)

    def _mostra_righe(self):
        from tkclienti.comuni import svuota
        svuota(self.titolo_righe)
        svuota(self.box_righe)
        self.titolo_righe.addLayout(titolo_card(T("Righe ({0})", len(self.righe)), "lista", destra=pulsante(
            T("Aggiungi"), self._aggiungi_riga, "piu", "accento", "#ffffff")))
        if not self.righe:
            l = QLabel(T("Nessuna riga. Premi «Aggiungi» per prendere un articolo dal listino o scriverlo a mano."))
            l.setWordWrap(True)
            l.setObjectName("piccolo")
            self.box_righe.addWidget(l)
        self.editor = []
        for i, r in enumerate(self.righe):
            if i:
                sep = QWidget()
                sep.setFixedHeight(1)
                sep.setStyleSheet("background:#e2e8f0;")
                self.box_righe.addWidget(sep)
            e = _EditorRiga(r, self._totali, lambda _=False, x=r: self._togli(x))
            self.editor.append(e)
            self.box_righe.addWidget(e)
        self._totali()

    def _togli(self, r):
        self.righe.remove(r)
        self._mostra_righe()

    def _calcolo(self):
        return calcola_totali(self.righe, leggi_numero(self.iva.testo()), leggi_numero(self.sconto.testo()))

    def _totali(self):
        if not hasattr(self, "box_tot"):
            return
        from tkclienti.comuni import svuota
        svuota(self.box_tot)
        imp, iva, tot = self._calcolo()
        self.box_tot.addWidget(info_riga(T("Imponibile"), euro(imp)))
        self.box_tot.addWidget(info_riga(T("IVA {0}%", percentuale(leggi_numero(self.iva.testo()))), euro(iva)))
        self.box_tot.addWidget(info_riga(T("TOTALE"), euro(tot), ACCENTO_SCURO, grande=True))
        manca = T("Scegli il cliente per salvare") if self.cliente is None else (
            T("Aggiungi almeno una riga per salvare") if not self.righe else "")
        if hasattr(self, "l_manca"):
            self.l_manca.setText(manca)
            self.l_manca.setVisible(bool(manca))
            self.b_salva.setEnabled(not manca)
            self.b_salva2.setEnabled(not manca)

    def _scegli_cliente(self):
        c = scegli_cliente(self.ctx)
        if c is not None:
            self.cliente = c
            self.testa_p.clienteId = c.id
            self._mostra_cliente()

    def _scegli_data(self):
        q = scegli_data(self.ctx.finestra, self.testa_p.data)
        if q is not None:
            d = datetime.fromtimestamp(self.testa_p.data / 1000)  # tiene l'ora, cambia solo il giorno
            nuova = datetime(q.year(), q.month(), q.day(), d.hour, d.minute, d.second)
            self.testa_p.data = int(nuova.timestamp() * 1000)
            self._mostra_data()

    def _aggiungi_riga(self):
        r = aggiungi_riga(self.ctx)
        if r is not None:
            self.righe.append(r)
            self._mostra_righe()

    def _salva(self):
        c = self.cliente
        if c is None or not self.righe:
            return
        p = self.testa_p
        numero = self.numero.testo().strip()
        if numero and any(x.id != p.id and x.numero.strip().lower() == numero.lower()
                          for x in self.ctx.archivio.preventivi):
            self.numero.errore(T("C'è già un preventivo con questo numero"))
            avviso(self.ctx.finestra, T("C'è già il preventivo N° {0}: scegli un altro numero.", numero), tipo="avviso")
            return
        # vuoto = il prossimo numero, come prima
        p.numero = numero if numero or p.id == 0 else self.ctx.archivio.genera_numero()
        for e in self.editor:
            e.leggi()
        imp, iva, tot = self._calcolo()
        p.clienteId = c.id
        p.ivaPercentuale = leggi_numero(self.iva.testo())
        p.scontoGlobale = leggi_numero(self.sconto.testo())
        p.totaleImponibile, p.totaleIva, p.totale = imp, iva, tot
        p.note = self.note.testo().strip()
        # la commissione con cui è fatto si fissa solo alla creazione (serve alla nota nel dettaglio)
        if p.id == 0:
            p.commissionePerc = percentuale_effettiva(c.commissionePerc, self.ctx.impostazioni.commissione)
        try:
            pid = self.ctx.archivio.salva_preventivo(p, self.righe)
        except Exception as e:  # noqa: BLE001
            self.ctx.scrivi_log(f"salva preventivo: {e!r}")
            avviso(self.ctx.finestra, T("Preventivo non salvato: riprova."), tipo="avviso")
            return
        if self.nuovo:
            self.ctx.sostituisci_con(lambda: PaginaPreventivo(self.ctx, pid))
        else:
            self.ctx.indietro()
        self.ctx.avvisa(T("Preventivo salvato"))


# ───────────────────────── finestre: scelta del cliente e aggiunta di una riga ─────────────────────────

_STILE_ELENCO = ("QListWidget { background:#1e293b; border:1px solid #334155; border-radius:12px; color:#fff;"
                 " padding:4px; outline:0; } QListWidget::item { padding:8px 6px; border-radius:8px; }"
                 " QListWidget::item:selected { background:#2563eb; color:#fff; }"
                 " QListWidget::item:hover { background:#334155; }")


def scegli_cliente(ctx):
    d = TkDialog(ctx.finestra, 520)
    d.testa(None, T("Scegli il cliente"))
    e = QLineEdit()
    e.setPlaceholderText(T("Cerca per nome, telefono…"))
    d.corpo.addWidget(e)
    lista = QListWidget()
    lista.setStyleSheet(_STILE_ELENCO)
    lista.setMinimumHeight(360)
    d.corpo.addWidget(lista)
    esito = {"c": None}

    def riempi(t=""):
        lista.clear()
        for c in ctx.archivio.cerca_clienti(t):
            sotto = " · ".join(x for x in (c.telefono, c.citta) if x.strip())
            it = QListWidgetItem(f"{c.nominativo or T('(senza nome)')}" + (f"\n{sotto}" if sotto else ""))
            it.setData(Qt.ItemDataRole.UserRole, c.id)
            lista.addItem(it)
        if lista.count():
            lista.setCurrentRow(0)
        else:
            it = QListWidgetItem(T("Nessun cliente: aggiungilo da «Clienti» e torna qui"))
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            lista.addItem(it)

    def ok(it=None):
        it = it or lista.currentItem()
        if it is not None and it.data(Qt.ItemDataRole.UserRole):
            esito["c"] = ctx.archivio.cliente(it.data(Qt.ItemDataRole.UserRole))
            d.accept()
    e.textChanged.connect(riempi)
    e.returnPressed.connect(ok)
    lista.itemActivated.connect(ok)
    riempi()
    d.pulsanti([(T("Annulla"), "ghost", d.reject), (T("Scegli"), "accento", ok)])
    e.setFocus()
    d.exec()
    return esito["c"]


def aggiungi_riga(ctx):
    """Dal listino (ricerca) o scritta a mano; restituisce la RigaPreventivo o None."""
    d = TkDialog(ctx.finestra, 600)
    d.testa(None, T("Aggiungi una riga"))
    seg = QHBoxLayout()
    seg.setSpacing(6)
    stile = ("QPushButton { background:#1e293b; border:1px solid #334155; border-radius:10px; color:#cbd5e1;"
             " font-weight:800; min-height:34px; } QPushButton:checked { background:#2563eb; border-color:#2563eb;"
             " color:#fff; }")
    b_listino, b_mano = QPushButton(T("Dal listino")), QPushButton(T("Scritta a mano"))
    for b in (b_listino, b_mano):
        b.setCheckable(True)
        b.setStyleSheet(stile)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        seg.addWidget(b, 1)
    d.corpo.addLayout(seg)
    pile = QStackedWidget()
    d.corpo.addWidget(pile)
    esito = {"r": None}

    # dal listino
    w1 = QWidget()
    v1 = QVBoxLayout(w1)
    v1.setContentsMargins(0, 0, 0, 0)
    e = QLineEdit()
    e.setPlaceholderText(T("Codice, descrizione o EAN…"))
    v1.addWidget(e)
    lista = QListWidget()
    lista.setStyleSheet(_STILE_ELENCO)
    lista.setMinimumHeight(340)
    v1.addWidget(lista)
    pile.addWidget(w1)

    def cerca():
        lista.clear()
        trovati = ctx.archivio.cerca_articoli(e.text(), limite=50)
        from tkclienti.pagine_magazzino import testo_articolo
        scelti = campi_scelti(ctx.impostazioni.campi_listino)
        for a in trovati:
            # i dati scelti nelle Impostazioni, nel loro ordine
            it = QListWidgetItem(testo_articolo(a, scelti))
            it.setData(Qt.ItemDataRole.UserRole, a.id)
            lista.addItem(it)
        if trovati:
            lista.setCurrentRow(0)
        else:
            vuoto = ctx.archivio.n_articoli == 0
            it = QListWidgetItem(T("Listino vuoto: collega il file del listino nelle Impostazioni, oppure scrivi la "
                                 "riga a mano") if vuoto else T("Nessun articolo: prova un altro codice o parola"))
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            lista.addItem(it)
    attesa = QTimer(d, singleShot=True, interval=220, timeout=cerca)
    e.textChanged.connect(lambda _: attesa.start())

    def dal_listino(it=None):
        it = it or lista.currentItem()
        if it is None or not it.data(Qt.ItemDataRole.UserRole):
            return
        a = ctx.archivio.articolo(it.data(Qt.ItemDataRole.UserRole))
        if a is None:
            return
        esito["r"] = RigaPreventivo(articoloId=a.id, codice=a.codice, descrizione=a.descrizione, quantita=1,
                                    prezzoUnitario=a.prezzo_vendita, unitaMisura=a.unitaMisura)
        d.accept()
    lista.itemActivated.connect(dal_listino)
    e.returnPressed.connect(dal_listino)

    # a mano
    w2 = QWidget()
    v2 = QVBoxLayout(w2)
    v2.setContentsMargins(0, 0, 0, 0)
    v2.setSpacing(8)
    campi = {}
    for k, et in (("codice", T("Codice (facoltativo)")), ("descrizione", T("Descrizione")), ("qta", T("Quantità")),
                  ("prezzo", T("Prezzo €"))):
        l = QLabel(et)
        l.setObjectName("asotto")
        v2.addWidget(l)
        campi[k] = QLineEdit("1" if k == "qta" else "")
        v2.addWidget(campi[k])
    errore = QLabel("")
    errore.setObjectName("errore")
    v2.addWidget(errore)
    v2.addStretch(1)
    pile.addWidget(w2)

    def a_mano():
        if not campi["descrizione"].text().strip():
            errore.setText(T("Scrivi la descrizione"))
            campi["descrizione"].setFocus()
            return
        q = leggi_numero(campi["qta"].text())
        esito["r"] = RigaPreventivo(codice=campi["codice"].text().strip().upper(),
                                    descrizione=campi["descrizione"].text().strip(), quantita=q if q > 0 else 1.0,
                                    prezzoUnitario=leggi_numero(campi["prezzo"].text()))
        d.accept()
    for c in campi.values():
        c.returnPressed.connect(a_mano)

    def modo(mano):
        b_mano.setChecked(mano)
        b_listino.setChecked(not mano)
        pile.setCurrentIndex(1 if mano else 0)
        (campi["codice"] if mano else e).setFocus()
    b_listino.clicked.connect(lambda: modo(False))
    b_mano.clicked.connect(lambda: modo(True))
    d.pulsanti([(T("Annulla"), "ghost", d.reject),
                (T("Aggiungi"), "accento", lambda: a_mano() if pile.currentIndex() == 1 else dal_listino())])
    cerca()
    modo(ctx.archivio.n_articoli == 0)
    d.exec()
    return esito["r"]
