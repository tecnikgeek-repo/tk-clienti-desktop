"""Accettazione: arriva un cliente (la macchina entra in officina). Nome, contatti, i suoi dati (Vettura, Targa,
Km…) e i lavori richiesti: il cliente nasce o si aggiorna, il PDF da far firmare ha l'intestazione della tua attività
e va da solo nella cartella del cliente in tk-note. Come l'app (lib/schermate/accettazione.dart).
Qui anche i dati del cliente da compilare (EditorDati) e la scelta del settore."""
import os
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QCompleter, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from tkclienti import ACCENTO
from tkclienti.campi_cliente import (SETTORI, Campo as Dato, campi_da_mostrare, leggi_mezzi, nome_mezzo, salva_mezzo,
                                     scrivi_campi, scrivi_mezzi, settore_da, titolo_dati)
from tkclienti.comuni import Campo, Pagina, card, colonne, titolo_card
from tkclienti.grafica import TkDialog, chiedi_testo, conferma, etichetta, mini, pulsante, scegli


def settore_scelto(imp):
    return settore_da(imp.settore)


def titolo_dati_cliente(imp):
    return titolo_dati(settore_scelto(imp))


def scegli_settore(ctx, primo_avvio=False):
    """«Di cosa ti occupi?»: dice quali dati chiedere per ogni cliente (per l'officina vettura, targa, km)."""
    imp = ctx.impostazioni
    voci = [(s.id, "magazzino" if s.icona == "magazzino" else "attrezzi",
             s.nome + (f"  ·  {', '.join(s.campi)}" if s.campi else "")) for s in SETTORI]
    v = scegli(ctx.finestra, "Di cosa ti occupi?" if primo_avvio else "Il tuo settore", voci, imp.settore or None)
    if primo_avvio:
        imp.segna_settore_chiesto()
    if v is None:
        return None
    imp.imposta_settore(v)
    return settore_scelto(imp)


class EditorDati(QWidget):
    """I dati del cliente da compilare: una casella per ogni dato, «Aggiungi un dato», nome cambiato o tolto dal
    menu. Lavora sulla lista che riceve."""

    def __init__(self, dati, parent=None):
        super().__init__(parent)
        self.dati = dati
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(4)
        self.ridisegna()

    def ridisegna(self, dati=None):
        if dati is not None:
            self.dati = dati
        while self.v.count():
            it = self.v.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
            elif it.layout() is not None:
                lay = it.layout()
                while lay.count():
                    x = lay.takeAt(0).widget()
                    if x is not None:
                        x.deleteLater()
        for d in self.dati:
            r = QHBoxLayout()
            r.setSpacing(6)
            c = Campo(d.nome, d.valore, maiuscolo=True)
            c.cambiato.connect(lambda t, x=d: setattr(x, "valore", t))
            r.addWidget(c, 1)
            r.addWidget(mini("altro", "Rinomina o togli", lambda _=False, x=d: self._menu(x)), 0,
                        Qt.AlignmentFlag.AlignBottom)
            self.v.addLayout(r)
        agg = QHBoxLayout()
        agg.addWidget(pulsante("Aggiungi un dato", self._aggiungi, "piu", "link"))
        agg.addStretch(1)
        self.v.addLayout(agg)

    def _aggiungi(self):
        t = (chiedi_testo(self.window(), "Nuovo dato del cliente", "", "Nome del dato (es. Telaio, Colore)") or "")
        t = t.replace(":", " ").strip()
        if t and not any(x.nome.lower().strip() == t.lower() for x in self.dati):
            self.dati.append(Dato(t))
            self.ridisegna()

    def _menu(self, d):
        v = scegli(self.window(), d.nome, [("nome", "modifica", "Cambia il nome"), ("togli", "cestino", "Togli questo dato")])
        if v == "togli":
            self.dati.remove(d)
            self.ridisegna()
        elif v == "nome":
            t = (chiedi_testo(self.window(), "Nome del dato", d.nome, "Nome del dato") or "").replace(":", " ").strip()
            if t:
                d.nome = t
                self.ridisegna()


class PaginaAccettazione(Pagina):
    def __init__(self, ctx, cliente=None):
        super().__init__(ctx, "Accettazione", indietro=True)
        self.cliente = cliente
        imp = ctx.impostazioni
        self.l_sotto.setText("Il cliente, i suoi dati, il problema e i lavori da fare: il PDF da firmare va anche in tk-note")
        self.f = {k: Campo(t, maiuscolo=m) for k, t, m in (
            ("nome", "Nome", False), ("cognome", "Cognome / Ragione sociale", False), ("telefono", "Telefono", False),
            ("email", "Email", False), ("indirizzo", "Via e numero civico", False), ("citta", "Città", False))}
        self.problema = Campo("Cosa ha notato il cliente", righe=3, suggerimento="es. rumore quando frena")
        self.lavori = Campo("Un lavoro per riga", righe=5, suggerimento="es. Tagliando, Controllo freni")
        self.editor = EditorDati(campi_da_mostrare("", settore_scelto(imp)))
        # le vetture del cliente (nascoste nella sua scheda): se ne sceglie una, o se ne scrive una nuova
        self.mezzi = []
        self.scelta = QComboBox()
        self.scelta.currentIndexChanged.connect(self._cambia_mezzo)
        self.b_togli = mini("cestino", "Togli dall'elenco del cliente", self._togli_mezzo, "#dc2626")
        self.riga_mezzi = QWidget()
        rm = QHBoxLayout(self.riga_mezzi)
        rm.setContentsMargins(0, 0, 0, 0)
        rm.addWidget(self.scelta, 1)
        rm.addWidget(self.b_togli)
        self.f["nome"].cambiato.connect(lambda _: self.f["nome"].errore(""))
        # il nome cerca fra i clienti che ci sono già: sceglierne uno riempie tutto
        if cliente is None and ctx.archivio.clienti:
            nomi = sorted({c.nominativo for c in ctx.archivio.clienti if c.nominativo}, key=str.lower)
            comp = QCompleter(nomi, self.f["nome"].e)
            comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            comp.setFilterMode(Qt.MatchFlag.MatchContains)
            comp.activated.connect(self._scelto)
            self.f["nome"].e.setCompleter(comp)
        self.azioni.addWidget(pulsante("Salva l'accettazione", self._salva, "spunta", "accento", "#ffffff"))
        self._costruisci()
        if cliente is not None:
            self._riempi(cliente)

    def aggiorna(self):
        pass  # il modulo si costruisce una volta sola (non si perde quello che si sta scrivendo)

    def _costruisci(self):
        imp = self.ctx.impostazioni
        w, (c1, c2) = colonne(1, 1)
        k, v = card()
        v.addLayout(titolo_card("Cliente", "persona", ACCENTO))
        for x in ("nome", "cognome", "telefono", "email", "indirizzo", "citta"):
            v.addWidget(self.f[x])
        c1.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(titolo_dati_cliente(imp), "attrezzi", ACCENTO))
        v.addWidget(self.riga_mezzi)
        v.addWidget(self.editor)
        self._carica_mezzi(self.cliente)
        c2.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card("Problema riferito dal cliente", "nota", ACCENTO))
        v.addWidget(self.problema)
        c2.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card("Lavori da fare", "preventivo", ACCENTO))
        v.addWidget(self.lavori)
        v.addWidget(etichetta("Sul foglio stampato ci sono le righe vuote per scrivere a penna ricambi, lavori fatti "
                              "e prezzi.", "piccolo", a_capo=True))
        c2.addWidget(k)
        self.corpo.addWidget(w)
        self.corpo.addStretch(1)
        self.f["nome"].e.setFocus()

    def _riempi(self, c):
        self.cliente = c
        for k in ("nome", "cognome", "telefono", "email", "indirizzo", "citta"):
            self.f[k].e.setText(getattr(c, k))
        self._carica_mezzi(c)

    def _carica_mezzi(self, c):
        self.mezzi = leggi_mezzi(c.campi if c else "")
        self.scelta.blockSignals(True)
        self.scelta.clear()
        for m in self.mezzi:
            self.scelta.addItem(nome_mezzo(m))
        self.scelta.addItem("+ Aggiungi")
        self.scelta.setCurrentIndex(0)
        self.scelta.blockSignals(False)
        self.riga_mezzi.setVisible(bool(self.mezzi))
        self._cambia_mezzo()

    def _indice(self):
        i = self.scelta.currentIndex()
        return i if 0 <= i < len(self.mezzi) else None

    def _cambia_mezzo(self, *_):
        i = self._indice()
        self.editor.ridisegna(campi_da_mostrare(scrivi_campi(self.mezzi[i]) if i is not None else "",
                                                settore_scelto(self.ctx.impostazioni)))
        self.b_togli.setVisible(i is not None)

    def _togli_mezzo(self):
        i, a = self._indice(), self.ctx.archivio
        c = a.cliente(self.cliente.id) if self.cliente is not None else None
        if i is None or c is None:
            return
        if not conferma(self.ctx.finestra, f"Togliere {nome_mezzo(self.mezzi[i])}?",
                        f"Non compare più fra quelli di {c.nominativo}.", si="Togli"):
            return
        c = c.copia()
        del self.mezzi[i]
        c.campi = scrivi_mezzi(self.mezzi)
        a.salva_cliente(c)
        self.cliente = a.cliente(c.id) or c
        self._carica_mezzi(self.cliente)

    def _scelto(self, testo):
        c = next((x for x in self.ctx.archivio.clienti if x.nominativo == testo), None)
        if c is not None:
            self._riempi(c)

    def _salva(self):
        from tkclienti.coppia import trova_cliente_da_coppia
        from tkclienti.modelli import Cliente
        a, imp = self.ctx.archivio, self.ctx.impostazioni
        t = {k: self.f[k].testo().strip() for k in self.f}
        if not t["nome"] and not t["cognome"]:
            self.f["nome"].errore("Scrivi il nome del cliente")
            self.f["nome"].e.setFocus()
            return
        chi = " ".join(s for s in (t["nome"], t["cognome"]) if s)
        # il cliente: quello scelto, altrimenti si cerca per nome o telefono, altrimenti nasce
        if self.cliente is not None and self.cliente.nominativo.lower() == chi.lower():
            c = a.cliente(self.cliente.id)
        else:
            c = trova_cliente_da_coppia(a, {"nome": chi, "telefono": t["telefono"]})
        c = c.copia() if c is not None else Cliente()
        if c.nominativo.lower() != chi.lower():
            c.nome, c.cognome = t["nome"], t["cognome"]
        # quello scritto qui è il dato di oggi: sostituisce quello di prima (i km cambiano)
        for k in ("telefono", "email", "indirizzo", "citta"):
            if t[k]:
                setattr(c, k, t[k])
        # la vettura: quella scelta si aggiorna (i km cambiano), una nuova si aggiunge all'archivio del cliente
        stesso = self.cliente is not None and c.id == self.cliente.id
        c.campi = salva_mezzo(c.campi, self._indice() if stesso else None, self.editor.dati)
        cid = a.salva_cliente(c)
        c = a.cliente(cid) or c
        lavori = [r.strip() for r in self.lavori.testo().split("\n") if r.strip()]
        dati = [Dato(x.nome, x.valore.strip()) for x in self.editor.dati if x.valore.strip()]
        problema = self.problema.testo().strip()
        percorso = crea_pdf_accettazione(imp, c, dati, lavori, problema=problema)
        from tkclienti.coppia import manda_accettazione_a_tk_note
        self.ctx.sostituisci_con(lambda: _pagina_cliente(self.ctx, cid))
        manda_accettazione_a_tk_note(self.ctx, percorso, c)
        fatta(self.ctx, c, dati, lavori, percorso, problema)


def _pagina_cliente(ctx, cid):
    from tkclienti.pagine_clienti import PaginaCliente
    return PaginaCliente(ctx, cid)


def crea_pdf_accettazione(imp, c, dati, lavori, data=None, problema=""):
    """Il PDF nella cartella dei documenti del programma; il percorso."""
    from tkclienti.pdf_accettazione import crea_pdf, nome_file_accettazione
    from tkclienti.util import data_dir
    data = data or datetime.now()
    cartella = os.path.join(data_dir(), "accettazioni")
    os.makedirs(cartella, exist_ok=True)
    percorso = os.path.join(cartella, nome_file_accettazione(c, data))
    return crea_pdf(c, dati, lavori, imp.intestazione, percorso, data, titolo_dati_cliente(imp), problema)


def fatta(ctx, c, dati, lavori, percorso, problema=""):
    """Accettazione salvata: stampa o apri il PDF."""
    from tkclienti.comuni import apri_url
    from PySide6.QtCore import QUrl
    d = TkDialog(ctx.finestra, 460)
    d.testa(None, "Accettazione salvata", c.nominativo)
    righe = ([f"{x.nome}: {x.valore}" for x in dati] + ([f"Problema: {problema}"] if problema else [])
             + [f"• {l}" for l in lavori])
    if righe:
        l = QLabel("\n".join(righe))
        l.setWordWrap(True)
        l.setStyleSheet("color:#e2e8f0; font-size:13px;")
        d.corpo.addWidget(l)
    d.corpo.addWidget(etichetta("Il PDF ha le righe da riempire a penna e lo spazio per la firma del cliente.", "piccolo"))

    def stampa():
        from tkclienti.pdf_accettazione import stampa as st
        if st(d, c, dati, lavori, ctx.impostazioni.intestazione, titolo_dati=titolo_dati_cliente(ctx.impostazioni),
              problema=problema):
            ctx.avvisa("Accettazione stampata")
            d.accept()
    d.pulsanti([("Chiudi", "ghost", d.reject),
                ("Apri il PDF", "ghost", lambda: apri_url(QUrl.fromLocalFile(percorso).toString())),
                ("Stampa", "accento", stampa)])
    d.exec()
