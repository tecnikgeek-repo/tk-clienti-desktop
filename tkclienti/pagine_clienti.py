"""Home (preventivi del mese e dell'anno con le cifre nascoste, azioni rapide, ultimi preventivi) e clienti:
elenco con ricerca, scheda (riepilogo, contatti, anagrafica, storico preventivi) e modulo. Come l'app per telefono."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from tkclienti import ACCENTO, ACCENTO_SCURO
from tkclienti.comuni import (AMBRA, VERDE, Campo, Pagina, apri_url, avatar, card, casella_ricerca, colonne,
                              griglia_campi, info_riga, pilla, pilla_stato, titolo_card, titolo_sezione)
from tkclienti.formati import INIZIALI_MESI, MESI, data, euro, euro_tondo, leggi_numero, per_campo, percentuale
from tkclienti.grafica import (GRIGIO_300, GRIGIO_400, GRIGIO_500, NAVY, Barre, StatoVuoto, avviso, conferma, ic, pulsante,
                               riepilogo)
from tkclienti.modelli import Cliente
from tkclienti.lingua import T


def riga_preventivo(ctx, p, mostra_cliente=True):
    """Card di un preventivo negli elenchi."""
    c, v = card(cliccabile=True, margini=(14, 12, 16, 12))
    h = QHBoxLayout()
    h.setSpacing(12)
    box = QLabel()
    box.setFixedSize(42, 42)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.setStyleSheet("background:rgba(37,99,235,.11); border-radius:13px;")
    box.setPixmap(ic("preventivo", ACCENTO_SCURO, 20).pixmap(20, 20))
    h.addWidget(box)
    col = QVBoxLayout()
    col.setSpacing(2)
    r1 = QHBoxLayout()
    r1.setSpacing(8)
    t = QLabel(T("N° {0}", p.numero))
    t.setObjectName("nome")
    r1.addWidget(t)
    r1.addWidget(pilla_stato(p.stato))
    r1.addStretch(1)
    col.addLayout(r1)
    sotto = f"{ctx.archivio.nome_cliente(p.clienteId)} · {data(p.data)}" if mostra_cliente else data(p.data)
    s = QLabel(sotto)
    s.setObjectName("piccolo")
    s.setTextFormat(Qt.TextFormat.PlainText)
    col.addWidget(s)
    h.addLayout(col, 1)
    tot = QLabel(euro(p.totale))
    tot.setStyleSheet(f"color:{NAVY}; font-size:14.5px; font-weight:800;")
    h.addWidget(tot)
    v.addLayout(h)
    c.clic.connect(lambda pid=p.id: ctx.apri_preventivo(pid))
    return c


# ───────────────────────── home ─────────────────────────

class PaginaHome(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Panoramica"))
        self.l_sotto.setText(T("Clienti, listino e preventivi"))
        self.b_cifre = pulsante("", self._cifre, "occhio", "")
        self.azioni.addWidget(self.b_cifre)
        self.azioni.addWidget(pulsante(T("Nuovo articolo"), lambda: ctx.apri_articolo(0), "articolo+"))

    def _cifre(self):
        imp = self.ctx.impostazioni
        imp.nascondi_cifre(not imp.cifre_nascoste)
        self.aggiorna()

    def riempi(self):
        a, imp = self.ctx.archivio, self.ctx.impostazioni
        from tkclienti.coppia import riquadro_arrivo, riquadro_sapevi
        arrivo = riquadro_arrivo(self.ctx)  # arrivato da tk-note su un altro dispositivo
        if arrivo is not None:
            self.corpo.addWidget(arrivo)
        sapevi = riquadro_sapevi(self.ctx)  # «Lo sapevi che…» se tk-note non c'è da nessuna parte
        if sapevi is not None:
            self.corpo.addWidget(sapevi)
        nascoste = imp.cifre_nascoste
        self.b_cifre.setText(T("Mostra le cifre") if nascoste else T("Nascondi le cifre"))
        self.b_cifre.setIcon(ic("occhio" if nascoste else "occhio-chiuso", NAVY, 18))
        ora = datetime.now()
        tutti = a.preventivi
        anno = [p for p in tutti if datetime.fromtimestamp(p.data / 1000).year == ora.year]
        mese = [p for p in anno if datetime.fromtimestamp(p.data / 1000).month == ora.month]

        def cifra(v):
            return (T("••••• €")) if nascoste else euro_tondo(v)

        n = len(mese)
        mesi = [sum(p.totale for p in anno if datetime.fromtimestamp(p.data / 1000).month == m) for m in range(1, 13)]
        self.corpo.addWidget(riepilogo(
            [(T("Preventivi del mese"), cifra(sum(p.totale for p in mese)),
              T("1 preventivo a {0}", MESI[ora.month - 1]) if n == 1 else T("{0} preventivi a {1}", n, MESI[ora.month - 1]), None),
             (T("Anno {0}", ora.year), cifra(sum(p.totale for p in anno)), T("{0} in tutto", len(anno)), None),
             (T("Clienti"), len(a.clienti), T("in anagrafica"), lambda: self.ctx.sezione("clienti")),
             (T("Articoli"), a.n_articoli, T("a listino"), lambda: self.ctx.sezione("magazzino"))],
            Barre(T("Preventivi {0}", ora.year), list(zip(INIZIALI_MESI, mesi)), ora.month - 1)))

        w, (c1, c2) = colonne(1, 1)
        for icona, colore, titolo, sotto, k in (
                ("persone", ACCENTO, T("Clienti"),
                 T("{0} in anagrafica", len(a.clienti)) if a.clienti else T("Anagrafica, contatti e storico"), "clienti"),
                ("magazzino", AMBRA, T("Magazzino"),
                 T("{0} articoli a listino", a.n_articoli) if a.n_articoli else T("Listino prodotti e giacenze"), "magazzino"),
                ("grafico", VERDE, T("Andamento e commissioni"), T("Fatturato e provvigioni per giorno, mese, anno"),
                 "andamento")):
            c, v = card(cliccabile=True, margini=(14, 12, 14, 12))
            h = QHBoxLayout()
            h.setSpacing(12)
            from tkclienti.grafica import riquadro_icona
            h.addWidget(riquadro_icona(icona, colore, 42))
            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(titolo)
            t.setObjectName("nome")
            col.addWidget(t)
            ss = QLabel(sotto)
            ss.setObjectName("piccolo")
            col.addWidget(ss)
            h.addLayout(col, 1)
            fr = QLabel()
            fr.setPixmap(ic("avanti", GRIGIO_300, 18).pixmap(18, 18))
            h.addWidget(fr)
            v.addLayout(h)
            c.clic.connect(lambda x=k: self.ctx.sezione(x))
            c1.addWidget(c)
        testa = QHBoxLayout()
        testa.addWidget(titolo_sezione(T("Ultimi preventivi")))
        testa.addStretch(1)
        testa.addWidget(pulsante(T("Vedi tutti ({0})", len(tutti)), lambda: self.ctx.sezione("preventivi"), stile="link"))
        c2.addLayout(testa)
        if not tutti:
            c2.addWidget(StatoVuoto("preventivo", T("Nessun preventivo"), T("Premi «Nuovo preventivo» per fare il primo")))
        for p in tutti[:5]:
            c2.addWidget(riga_preventivo(self.ctx, p))
        self.corpo.addWidget(w)


# ───────────────────────── elenco clienti ─────────────────────────

class PaginaClienti(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Clienti"))
        self.cerca = ""
        self.azioni.addWidget(pulsante(T("Nuovo cliente"), lambda: ctx.modifica_cliente(), "persona+", "accento",
                                       "#ffffff"))
        self.ricerca = casella_ricerca(T("Cerca per nome, telefono, email, P.IVA, città…"), self._cambia)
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
        clienti = a.cerca_clienti(self.cerca)
        self.l_sotto.setText(T("{0} in anagrafica", len(a.clienti)) if not self.cerca else T("{0} risultati", len(clienti)))
        if not clienti:
            self.corpo.addWidget(
                StatoVuoto("persone", T("Nessun cliente"),
                           T("Premi «Nuovo cliente» per aggiungere il primo, oppure collega il file dei clienti nelle "
                           "Impostazioni")) if not self.cerca else
                StatoVuoto("cerca", T("Nessun risultato"), T("Cambia la ricerca o aggiungi un nuovo cliente")))
            return
        w, cols = colonne(1, 1)
        for i, c in enumerate(clienti[:400]):
            cols[i % 2].addWidget(self._riga(c))
        self.corpo.addWidget(w)

    def _riga(self, c):
        nome = c.nominativo or T("(senza nome)")
        k, v = card(cliccabile=True, margini=(14, 12, 14, 12))
        h = QHBoxLayout()
        h.setSpacing(12)
        h.addWidget(avatar(nome))
        col = QVBoxLayout()
        col.setSpacing(1)
        r1 = QHBoxLayout()
        t = QLabel(nome)
        t.setObjectName("nome")
        t.setTextFormat(Qt.TextFormat.PlainText)
        r1.addWidget(t)
        if c.tag.strip():
            r1.addWidget(pilla(c.tag, ACCENTO))
        r1.addStretch(1)
        col.addLayout(r1)
        dettagli = " · ".join(s for s in (c.telefono, c.email) if s.strip())
        luogo = ", ".join(s for s in (c.indirizzo, c.cap, c.citta, c.provincia) if s.strip())
        for testo, colore in ((dettagli, GRIGIO_500), (luogo, GRIGIO_400)):
            if testo:
                x = QLabel(testo)
                x.setTextFormat(Qt.TextFormat.PlainText)
                x.setStyleSheet(f"color:{colore}; font-size:12.5px; font-weight:600;")
                col.addWidget(x)
        h.addLayout(col, 1)
        fr = QLabel()
        fr.setPixmap(ic("avanti", GRIGIO_300, 18).pixmap(18, 18))
        h.addWidget(fr)
        v.addLayout(h)
        k.clic.connect(lambda cid=c.id: self.ctx.apri_cliente(cid))
        return k


# ───────────────────────── scheda cliente ─────────────────────────

class PaginaCliente(Pagina):
    def __init__(self, ctx, cid):
        super().__init__(ctx, T("Cliente"), indietro=True)
        self.cid = cid
        from tkclienti import coppia
        self.azioni.addWidget(pulsante(T("Cartella in tk-note"), lambda: coppia.apri_in_tk_note(ctx, self._c()),
                                       "cartella", ""))
        self.azioni.addWidget(pulsante(T("Modifica"), lambda: ctx.modifica_cliente(self._c()), "modifica", ""))
        self.azioni.addWidget(pulsante(T("Elimina"), self._elimina, "cestino", "", "#dc2626"))
        self.azioni.addWidget(pulsante(T("Preventivo"), lambda: ctx.nuovo_preventivo(cid), "preventivo+", "accento",
                                       "#ffffff"))

    def _c(self):
        return self.ctx.archivio.cliente(self.cid)

    def _elimina(self):
        c = self._c()
        if c is None:
            return
        n = len(self.ctx.archivio.preventivi_di(c.id))
        if n:
            avviso(self.ctx.finestra, T("{0} ha {1} preventivi. Elimina prima i preventivi, poi il cliente.", c.nominativo, n),
                   T("Non si può eliminare"), "avviso")
            return
        if not conferma(self.ctx.finestra, T("Eliminare il cliente?"), T("Confermi l'eliminazione di {0}?", c.nominativo),
                        tipo="cestino"):
            return
        self.ctx.archivio.elimina_cliente(c)
        self.ctx.indietro()

    def riempi(self):
        a = self.ctx.archivio
        c = self._c()
        if c is None:
            self.l_titolo.setText(T("Cliente eliminato"))
            return
        prev = a.preventivi_di(c.id)
        self.l_titolo.setText(c.nominativo or T("Cliente"))
        self.l_sotto.setText(c.citta or T("Scheda cliente"))
        w, (c1, c2) = colonne(5, 6)
        k, v = card()
        v.addLayout(titolo_card(T("Riepilogo"), "grafico"))
        cifre = QHBoxLayout()
        cifre.setSpacing(10)
        for et, val, col in ((T("PREVENTIVI"), str(len(prev)), ACCENTO),
                             (T("FATTURATO"), euro(sum(p.totale for p in prev)), VERDE)):
            box = QLabel(f"<div style='color:{GRIGIO_500}; font-size:10.5px; font-weight:800'>{et}</div>"
                         f"<div style='color:{col}; font-size:18px; font-weight:800'>{val}</div>")
            box.setStyleSheet("background:#f8fafc; border-radius:12px; padding:10px 12px;")
            cifre.addWidget(box, 1)
        v.addLayout(cifre)
        if prev:
            v.addWidget(info_riga(T("Primo preventivo"), data(min(p.data for p in prev))))
            v.addWidget(info_riga(T("Ultimo preventivo"), data(max(p.data for p in prev))))
        c1.addWidget(k)

        k, v = card()
        v.addLayout(titolo_card(T("Contatti"), "telefono"))
        if not (c.telefono.strip() or c.email.strip() or c.pec.strip()):
            l = QLabel(T("Nessun contatto registrato"))
            l.setObjectName("piccolo")
            v.addWidget(l)
        from tkclienti.coppia import contatta
        for icona, testo, link in (("telefono", c.telefono, ""),
                                   ("posta", c.email, "mailto:" + c.email),
                                   ("spunta", T("PEC {0}", c.pec) if c.pec.strip() else "", "mailto:" + c.pec)):
            if testo.strip():
                azione = (lambda _=False: contatta(self.ctx, c.telefono)) if icona == "telefono" else                     (lambda _=False, u=link: apri_url(u))
                b = pulsante("  " + testo, azione, icona, "", ACCENTO)
                if icona == "telefono":
                    b.setToolTip(T("Chiama, WhatsApp o SMS"))
                b.setStyleSheet("QPushButton { background:transparent; border:0; text-align:left; padding:0 2px;"
                                " font-size:14px; } QPushButton:hover { color:#1d4ed8; text-decoration:underline; }")
                v.addWidget(b)
        if c.telefono.strip():
            from tkclienti.coppia import numero_whatsapp
            b = pulsante(T("  Scrivi su WhatsApp"), lambda: apri_url(
                f"https://api.whatsapp.com/send?phone={numero_whatsapp(c.telefono)}"), "chat", "", "#128C4A")
            b.setStyleSheet("QPushButton { background:transparent; border:0; text-align:left; padding:0 2px;"
                            " font-size:14px; } QPushButton:hover { text-decoration:underline; }")
            v.addWidget(b)
        c1.addWidget(k)

        if c.indirizzo_completo or c.piva or c.codiceFiscale or c.codiceSdi or c.tag:
            k, v = card()
            v.addLayout(titolo_card(T("Anagrafica"), "persona"))
            for et, val in ((T("Indirizzo"), c.indirizzo_completo), (T("P.IVA"), c.piva), (T("Cod. fiscale"), c.codiceFiscale),
                            (T("SDI"), c.codiceSdi), (T("Tag"), c.tag)):
                if val:
                    v.addWidget(info_riga(et, val))
            if c.commissionePerc >= 0:
                v.addWidget(info_riga(T("Commissione"), f"{percentuale(c.commissionePerc)}%"))
            c1.addWidget(k)
        if c.note.strip():
            k, v = card()
            v.addLayout(titolo_card(T("Note"), "nota"))
            l = QLabel(c.note)
            l.setWordWrap(True)
            l.setTextFormat(Qt.TextFormat.PlainText)
            l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            l.setStyleSheet(f"color:{NAVY}; font-size:13.5px;")
            v.addWidget(l)
            c1.addWidget(k)

        c2.addWidget(titolo_sezione(T("Storico preventivi ({0})", len(prev))))
        if not prev:
            c2.addWidget(StatoVuoto("preventivo", T("Nessun preventivo"),
                                    T("Premi «Preventivo» per fare il primo a questo cliente")))
        for p in prev:
            c2.addWidget(riga_preventivo(self.ctx, p, mostra_cliente=False))
        self.corpo.addWidget(w)


# ───────────────────────── modulo cliente ─────────────────────────

class PaginaModificaCliente(Pagina):
    def __init__(self, ctx, cliente=None):
        self.nuovo = cliente is None
        super().__init__(ctx, T("Nuovo cliente") if self.nuovo else T("Modifica cliente"), indietro=True)
        self.c = cliente.copia() if cliente else Cliente()
        c = self.c
        self.f = {
            "nome": Campo(T("Nome"), c.nome), "cognome": Campo(T("Cognome / Ragione sociale"), c.cognome),
            "telefono": Campo(T("Telefono"), c.telefono), "email": Campo(T("Email"), c.email),
            "piva": Campo(T("Partita IVA"), c.piva), "codiceFiscale": Campo(T("Codice fiscale"), c.codiceFiscale, maiuscolo=True),
            "codiceSdi": Campo(T("Codice SDI / Univoco"), c.codiceSdi, maiuscolo=True), "pec": Campo(T("PEC"), c.pec),
            "indirizzo": Campo(T("Via e numero civico"), c.indirizzo), "cap": Campo(T("CAP"), c.cap),
            "provincia": Campo(T("Prov."), c.provincia, maiuscolo=True), "citta": Campo(T("Città"), c.citta),
            "tag": Campo(T("Tag (es. PRIVATO, AZIENDA, VIP)"), c.tag, maiuscolo=True),
            "note": Campo(T("Note"), c.note, righe=3),
            "commissione": Campo(T("Commissione % per questo cliente"),
                                 percentuale(c.commissionePerc) if c.commissionePerc >= 0 else "",
                                 suggerimento=T("Vuoto = la percentuale predefinita")),
        }
        self.f["nome"].cambiato.connect(lambda _: self.f["nome"].errore(""))
        if self.nuovo:
            self.azioni.addWidget(pulsante(T("Salva soltanto"), self._salva, "spunta", ""))
            self.azioni.addWidget(pulsante(T("Salva e crea preventivo"), lambda: self._salva(preventivo=True),
                                           "preventivo+", "accento", "#ffffff"))
        else:
            self.azioni.addWidget(pulsante(T("Salva modifiche"), self._salva, "spunta", "accento", "#ffffff"))
        self._costruisci()

    def aggiorna(self):
        pass  # il modulo si costruisce una volta sola (non si perde quello che si sta scrivendo)

    def _costruisci(self):
        f = self.f
        w, (c1, c2) = colonne(1, 1)
        for col, titolo, icona, colore, campi in (
                (c1, T("Anagrafica"), "persona", ACCENTO, [f["nome"], f["cognome"], f["telefono"], f["email"]]),
                (c1, T("Indirizzo"), "mappa", ACCENTO, [f["indirizzo"], griglia_campi([f["cap"], f["provincia"]]),
                                                     f["citta"]]),
                (c2, T("Dati fiscali"), "preventivo", ACCENTO, [f["piva"], f["codiceFiscale"], f["codiceSdi"], f["pec"]]),
                (c2, T("Note e categoria"), "nota", ACCENTO, [f["tag"], f["note"]])):
            k, v = card()
            v.addLayout(titolo_card(titolo, icona, colore))
            for x in campi:
                v.addWidget(x)
            col.addWidget(k)
        k, v = card()
        v.addLayout(titolo_card(T("Commissione agente"), "percentuale", VERDE))
        v.addWidget(f["commissione"])
        l = QLabel(T("Lascia vuoto per usare la percentuale delle Impostazioni. Compila solo se questo cliente ha una "
                   "commissione diversa."))
        l.setWordWrap(True)
        l.setObjectName("piccolo")
        v.addWidget(l)
        c2.addWidget(k)
        self.corpo.addWidget(w)
        self.corpo.addStretch(1)
        f["nome"].e.setFocus()

    def _salva(self, preventivo=False):
        f = self.f
        if not f["nome"].testo().strip() and not f["cognome"].testo().strip():
            f["nome"].errore(T("Scrivi il nome o il cognome"))
            f["nome"].e.setFocus()
            return
        c = self.c
        for k in ("nome", "cognome", "telefono", "email", "piva", "codiceFiscale", "codiceSdi", "pec", "indirizzo",
                  "cap", "provincia", "citta", "tag", "note"):
            setattr(c, k, f[k].testo().strip())
        comm = f["commissione"].testo().strip()
        c.commissionePerc = -1.0 if not comm else leggi_numero(comm)
        cid = self.ctx.archivio.salva_cliente(c)
        if preventivo:
            self.ctx.sostituisci_con(lambda: self.ctx.pagina_modulo_preventivo(cliente_id=cid))
        elif self.nuovo:
            self.ctx.sostituisci_con(lambda: PaginaCliente(self.ctx, cid))
        else:
            self.ctx.indietro()
        self.ctx.avvisa(T("Cliente salvato"))
