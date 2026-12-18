"""Magazzino: elenco articoli con ricerca (a pagine: il listino può avere migliaia di righe), importazione di un CSV o
Excel al volo, scheda articolo con prezzi, giacenza, carico/scarico e movimenti. Come l'app per telefono."""
import html
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from tkclienti import ACCENTO, ACCENTO_SCURO
from tkclienti.archivio import LISTINO
from tkclienti.campi_listino import campi_scelti, colonne_articolo, dati_articolo
from tkclienti.comuni import (AMBRA, AMBRA_SCURO, ROSSO, VERDE, VERDE_SCURO, Campo, Pagina, card, casella_ricerca,
                              codice_articolo, colonne, griglia_campi, nota_blu, pilla, titolo_card, titolo_sezione)
from tkclienti.formati import data_ora, euro, leggi_numero, numero, per_campo
from tkclienti.grafica import GRIGIO_500, NAVY, StatoVuoto, avviso, conferma, ic, info_riga, pulsante, scelta
from tkclienti.modelli import (ORIGINE_LISTINO, ORIGINE_MANUALE, Articolo, da_altro_listino, da_listino,
                               nome_altro_listino)
from tkclienti.util import cartella_documenti_utente
from tkclienti.lingua import T, mostra, noti

# restano in italiano nei dati (li legge anche il telefono), si traducono solo a video
noti("CARICO", "SCARICO", "CARICO manuale", "SCARICO manuale", "PZ")


def _unita(testo):
    """L'unità di misura scritta: quella di serie torna «PZ», com'è nei dati."""
    t = testo.strip()
    return "PZ" if not t or t.upper() == mostra("PZ").upper() else t

PAGINA = 150

# i dati corti: se stanno in testa alla scelta vanno in fila nella prima riga (come dati_articolo.dart)
_CORTI = {"codice", "prezzo", "prezzo_listino", "prezzo_rivenditore", "giacenza", "unita_misura", "pagina", "ean13"}


def parti_articolo(a, scelti):
    """(in fila, sotto): i dati scelti di un articolo, nel loro ordine; quelli corti in testa stanno in fila."""
    dati = dati_articolo(a, scelti)
    n = 0
    while n < len(dati) and dati[n][0] in _CORTI:
        n += 1
    return dati[:n], dati[n:]


def _corto_testo(a, k, v):
    return {"codice": a.codice, "prezzo": euro(a.prezzo_vendita), "prezzo_listino": T("Listino {0}", euro(a.prezzoListino)),
            "prezzo_rivenditore": T("Riv. {0}", euro(a.prezzoRivenditore)), "giacenza": T("giac. {0}", numero(a.giacenza)),
            "pagina": T("Pag. {0}", a.pagina), "ean13": T("EAN {0}", a.ean13)}.get(k, v)


def testo_articolo(a, scelti):
    """L'articolo in testo (elenco della ricerca nel preventivo): i dati scelti, nel loro ordine."""
    fila, sotto = parti_articolo(a, scelti)
    righe = ["   ·   ".join(_corto_testo(a, k, v) for k, _, v in fila)] if fila else []
    righe += [v if k == "descrizione" else f"{n}: {v}" for k, n, v in sotto]
    return "\n".join(righe)


class PaginaMagazzino(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Magazzino"))
        self.cerca = ""
        self.limite = PAGINA
        self.pieno = False
        self.azioni.addWidget(pulsante(T("Importa CSV o Excel"), self._importa, "scarica", ""))
        self.azioni.addWidget(pulsante(T("Nuovo articolo"), lambda: ctx.apri_articolo(0), "articolo+", "accento",
                                       "#ffffff"))
        self.ricerca = casella_ricerca(T("Cerca per codice, descrizione, EAN…"), self._cambia, ritardo=220)
        self.sopra.addWidget(self.ricerca)
        self.scroll.verticalScrollBar().valueChanged.connect(self._scorre)

    def _cambia(self, t):
        self.cerca = t
        self.limite = PAGINA
        self.aggiorna()

    def cerca_dentro(self):
        self.ricerca.setFocus()
        self.ricerca.selectAll()
        return True

    def _scorre(self, v):
        b = self.scroll.verticalScrollBar()
        if b.maximum() - v < 600 and self.pieno:
            self.limite += PAGINA
            self.aggiorna()

    def _importa(self):
        """CSV o Excel scelto al volo (senza collegarlo): aggiorna o aggiunge gli articoli."""
        dove = self.ctx.impostazioni.value("cartella_import", "") or cartella_documenti_utente()
        percorso, _ = QFileDialog.getOpenFileName(self.ctx.finestra, T("Importa un listino"), dove,
                                                  T("Listino (*.csv *.xlsx);;Tutti i file (*)"))
        if not percorso:
            return
        self.ctx.impostazioni.setValue("cartella_import", os.path.dirname(percorso))
        nome = os.path.basename(percorso)
        lettura = nome if nome.lower().endswith(".xlsx") else "file.csv"

        def lavoro():
            # ogni file importato è un listino a sé (col nome del file): i listini di prima restano
            with open(percorso, "rb") as fh:
                dati = fh.read()
            return self.ctx.sincronia.importa_altro_listino(dati, lettura, os.path.splitext(nome)[0])

        def fatto(e):
            avviso(self.ctx.finestra, e.messaggio, T("Importazione completata") if e.ok else T("Importazione con avvisi"),
                   "ok" if e.ok else "avviso")
            self.aggiorna()
        self.ctx.lavoro(lavoro, fatto, T("Importo il listino"))

    def riempi(self):
        a = self.ctx.archivio
        articoli = a.cerca_articoli(self.cerca, limite=self.limite)
        self.pieno = len(articoli) >= self.limite
        self.l_sotto.setText(T("{0} articoli", a.n_articoli) if not self.cerca.strip() else
                             T("{0}{1} risultati", len(articoli), '+' if self.pieno else ''))
        if not articoli:
            self.corpo.addWidget(
                StatoVuoto("magazzino", T("Nessun articolo"), T("Collega il file del listino nelle Impostazioni per "
                                                           "caricare i prodotti, o importa un CSV/Excel"))
                if not self.cerca.strip() else StatoVuoto("cerca", T("Nessun risultato"), T("Prova un altro codice o parola")))
            return
        w, cols = colonne(1, 1)
        for i, x in enumerate(articoli):
            cols[i % 2].addWidget(self._riga(x))
        self.corpo.addWidget(w)

    def _riga(self, x):
        # i dati scelti nelle Impostazioni, nel loro ordine: quelli corti in testa in fila, gli altri sotto
        k, v = card(cliccabile=True, margini=(14, 10, 14, 10), spazio=4)
        fila, sotto = parti_articolo(x, campi_scelti(self.ctx.impostazioni.campi_listino))
        h = QHBoxLayout()
        h.setSpacing(8)
        for chiave, _, val in fila:
            if chiave == "codice":
                h.addWidget(codice_articolo(x.codice))
            elif chiave == "giacenza":
                h.addWidget(pilla(f"{numero(x.giacenza)} {mostra(x.unitaMisura)}", VERDE if x.giacenza > 0 else ROSSO))
            else:
                p = QLabel(_corto_testo(x, chiave, val))
                p.setTextFormat(Qt.TextFormat.PlainText)
                p.setStyleSheet(f"color:{ACCENTO_SCURO}; font-size:14px; font-weight:800;" if chiave.startswith("prezzo")
                                else f"color:{GRIGIO_500}; font-size:12.5px; font-weight:700;")
                h.addWidget(p)
        h.addStretch(1)
        if x.origine == ORIGINE_MANUALE:
            h.addWidget(pilla(T("a mano"), AMBRA))
        elif da_altro_listino(x.origine):
            h.addWidget(pilla(nome_altro_listino(x.origine)[:28], AMBRA_SCURO))
        if h.count() > 1:
            v.addLayout(h)
        for chiave, nome, val in sotto:
            d = QLabel()
            d.setWordWrap(True)
            if chiave == "descrizione":
                d.setTextFormat(Qt.TextFormat.PlainText)
                d.setText(val)
                d.setStyleSheet(f"color:{GRIGIO_500}; font-size:13px; font-weight:600;")
            else:
                d.setTextFormat(Qt.TextFormat.RichText)
                d.setText(f'<span style="color:{GRIGIO_500}; font-weight:600;">{html.escape(nome)}:</span> '
                          f'<span style="color:{NAVY}; font-weight:700;">{html.escape(val)}</span>')
                d.setStyleSheet("font-size:13px;")
            v.addWidget(d)
        k.clic.connect(lambda aid=x.id: self.ctx.apri_articolo(aid))
        return k


class PaginaArticolo(Pagina):
    def __init__(self, ctx, aid=0):
        self.nuovo = aid == 0
        super().__init__(ctx, T("Nuovo articolo"), indietro=True)
        self.a = (ctx.archivio.articolo(aid) if aid else None) or Articolo()
        a = self.a
        if not self.nuovo:
            self.l_titolo.setText(a.codice)
            self.l_sotto.setText(a.descrizione)
            self.azioni.addWidget(pulsante(T("Elimina"), self._elimina, "cestino", "", ROSSO))
        self.azioni.addWidget(pulsante(T("Salva"), self._salva, "spunta", "accento", "#ffffff"))
        self.codice = Campo(T("Codice"), a.codice, maiuscolo=True)
        self.descrizione = Campo(T("Descrizione"), a.descrizione, righe=2)
        self.ean = Campo(T("EAN13"), a.ean13)
        self.um = Campo(T("U.M."), mostra(a.unitaMisura or "PZ"), maiuscolo=True)
        self.listino = Campo(T("Prezzo di listino €"), per_campo(a.prezzoListino) if not self.nuovo else "", numeri=True)
        self.rivenditore = Campo(T("Prezzo rivenditore € (quello del preventivo)"),
                                 per_campo(a.prezzoRivenditore) if not self.nuovo else "", numeri=True)
        self.giacenza = Campo(T("Giacenza attuale (si sovrascrive)"), per_campo(a.giacenza), numeri=True)
        self.delta = Campo(T("Quantità (+/−)"), "", numeri=True)
        self.causale = Campo(T("Causale"), "")
        self.codice.cambiato.connect(lambda _: self.codice.errore(""))
        self._costruisci()

    def aggiorna(self):
        pass

    def _costruisci(self):
        w, (c1, c2) = colonne(1, 1)
        if not self.nuovo and da_listino(self.a.origine):
            c1.addWidget(nota_blu(T("Articolo del listino: se cambia nel file, la sincronizzazione lo aggiorna.")))
        k, v = card()
        v.addLayout(titolo_card(T("Dati articolo"), "magazzino", AMBRA))
        for x in (self.codice, self.descrizione, griglia_campi([self.ean, self.um])):
            v.addWidget(x)
        c1.addWidget(k)
        # le colonne in più del listino (Marca, Modello…) scelte nelle Impostazioni, nel loro ordine
        altri = colonne_articolo(self.a, campi_scelti(self.ctx.impostazioni.campi_listino))
        if altri:
            k, v = card()
            v.addLayout(titolo_card(T("Altri dati del listino"), "lista", AMBRA_SCURO))
            for c in altri:
                v.addWidget(info_riga(c.nome, c.valore))
            c1.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(T("Prezzi"), "euro"))
        v.addWidget(self.listino)
        v.addWidget(self.rivenditore)
        c1.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(T("Giacenza"), "magazzino", VERDE))
        v.addWidget(self.giacenza)
        if not self.nuovo:
            v.addWidget(titolo_sezione(T("Carico / scarico rapido")))
            v.addWidget(griglia_campi([self.delta, self.causale]))
            v.addWidget(pulsante(T("Registra movimento"), self._movimento, "scambia", ""))
        c2.addWidget(k)
        self.box_mov = QVBoxLayout()
        c2.addLayout(self.box_mov)
        self._movimenti()
        self.corpo.addWidget(w)
        self.corpo.addStretch(1)
        self.codice.e.setFocus()

    def _movimenti(self):
        from tkclienti.comuni import svuota
        svuota(self.box_mov)
        if self.nuovo:
            return
        mov = self.ctx.archivio.movimenti(self.a.id)
        if not mov:
            return
        k, v = card()
        v.addLayout(titolo_card(T("Movimenti ({0})", len(mov)), "aggiorna"))
        for m in mov[:20]:
            h = QHBoxLayout()
            h.setSpacing(8)
            fr = QLabel()
            fr.setPixmap(ic("scarica" if m.quantita >= 0 else "carica", VERDE if m.quantita >= 0 else ROSSO, 16)
                         .pixmap(16, 16))
            h.addWidget(fr)
            col = QVBoxLayout()
            col.setSpacing(0)
            t = QLabel(mostra(m.causale or m.tipo))
            t.setStyleSheet(f"color:{NAVY}; font-size:13px; font-weight:700;")
            col.addWidget(t)
            s = QLabel(data_ora(m.data))
            s.setObjectName("piccolo")
            col.addWidget(s)
            h.addLayout(col, 1)
            q = QLabel(f"{'+' if m.quantita > 0 else ''}{numero(m.quantita)} → {numero(m.giacenzaNuova)}")
            q.setStyleSheet(f"color:{VERDE_SCURO if m.quantita >= 0 else ROSSO}; font-size:12.5px; font-weight:800;")
            h.addWidget(q)
            v.addLayout(h)
        self.box_mov.addWidget(k)

    def _salva(self):
        a = self.a
        cod = self.codice.testo().strip()
        if not cod:
            self.codice.errore(T("Scrivi il codice"))
            return
        a.codice = cod
        a.descrizione = self.descrizione.testo().strip()
        a.ean13 = self.ean.testo().strip()
        a.unitaMisura = _unita(self.um.testo())
        a.prezzoListino = leggi_numero(self.listino.testo())
        a.prezzoRivenditore = leggi_numero(self.rivenditore.testo())
        a.giacenza = leggi_numero(self.giacenza.testo())
        if self.nuovo:
            a.origine = ORIGINE_MANUALE
        if self.ctx.archivio.salva_articolo(a) is None:
            self.codice.errore(T("Questo codice è già di un altro articolo"))
            return
        self.ctx.indietro()
        self.ctx.avvisa(T("Articolo salvato"))

    def _movimento(self):
        delta = leggi_numero(self.delta.testo())
        if delta == 0:
            self.ctx.avvisa(T("Scrivi la quantità: positiva per il carico, negativa per lo scarico"))
            return
        tipo = "CARICO" if delta >= 0 else "SCARICO"
        causale = self.causale.testo().strip() or f"{tipo} manuale"
        self.a = self.ctx.archivio.movimenta_giacenza(self.a, delta, tipo, causale)
        self.giacenza.imposta(per_campo(self.a.giacenza))
        self.delta.imposta("")
        self.causale.imposta("")
        self._movimenti()
        self.ctx.avvisa(T("{0} registrato: giacenza {1} {2}", mostra(tipo), numero(self.a.giacenza), mostra(self.a.unitaMisura)))

    def _elimina(self):
        if not conferma(self.ctx.finestra, T("Eliminare l'articolo?"),
                        T("L'articolo {0} sparisce con tutti i suoi movimenti.", self.a.codice), tipo="cestino"):
            return
        self.ctx.archivio.elimina_articolo(self.a)
        self.ctx.indietro()
