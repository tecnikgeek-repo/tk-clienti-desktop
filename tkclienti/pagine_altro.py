"""Andamento (fatturato e commissioni per giorno, mese o anno, con grafico a barre) e Impostazioni (commissione,
i tre file collegati, intestazione del PDF). Come l'app per telefono."""
import os
from datetime import date, datetime, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath
from PySide6.QtWidgets import QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from tkclienti import ACCENTO, ACCENTO_SCURO
from tkclienti.archivio import CLIENTI, LISTINO, PREVENTIVI
from tkclienti.comuni import (AMBRA, AMBRA_SCURO, VERDE, VERDE_SCURO, Campo, Pagina, Scelta, card, colonne,
                              griglia_campi, info_riga, titolo_card, titolo_sezione)
from tkclienti.formati import MESI_BREVI, data_ora, euro, leggi_numero, percentuale
from tkclienti.grafica import (GRIGIO_200, GRIGIO_300, GRIGIO_500, NAVY, NAVY_3, ROSSO, avviso, conferma, descrizione,
                               etichetta, mini,
                               pulsante)
from tkclienti.modelli import BASE_IMPONIBILE, BASE_TOTALE, ConfigCommissione, Intestazione, commissione_preventivo
from tkclienti import tk_coppia_nuvola as nuvola
from tkclienti.util import cartella_documenti_utente
from tkclienti import lingua
from tkclienti.lingua import LINGUA, T, decimale


# ───────────────────────── andamento ─────────────────────────

class _Gruppo:
    def __init__(self, etichetta):
        self.etichetta = etichetta
        self.fatturato = 0.0
        self.commissioni = 0.0
        self.n = 0


def _compatto(v):
    """«€1,2k», «€850»."""
    if v >= 1000:
        k = v / 1000
        return f"€{int(k) if k % 1 == 0 else decimale(f'{k:.1f}')}k"
    return f"€{int(v)}"


class Grafico(QWidget):
    """Barre arrotondate in alto, 3 linee di griglia, valori compatti sopra (fino a 12 barre), clic = dettaglio."""
    scelta = Signal(int)

    def __init__(self):
        super().__init__()
        self.gruppi, self.commissioni, self.scelto = [], True, None
        self.setMinimumHeight(260)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def imposta(self, gruppi, commissioni, scelto):
        self.gruppi, self.commissioni, self.scelto = gruppi, commissioni, scelto
        self.update()

    def mousePressEvent(self, e):
        if self.gruppi:
            i = int(e.position().x() / (self.width() / len(self.gruppi)))
            self.scelta.emit(max(0, min(i, len(self.gruppi) - 1)))

    def paintEvent(self, _):
        n = len(self.gruppi)
        if not n:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colore = QColor(VERDE if self.commissioni else ACCENTO)
        colore_sel = QColor(VERDE_SCURO if self.commissioni else ACCENTO_SCURO)
        valori = [g.commissioni if self.commissioni else g.fatturato for g in self.gruppi]
        massimo = max(max(valori), 1.0)
        sotto, sopra = 22.0, 18.0
        w, h = float(self.width()), float(self.height())
        altezza = h - sotto - sopra
        base = sopra + altezza
        slot = w / n
        spazio = 3.0
        larg = max(slot - spazio, 2.0)
        p.setPen(QColor(GRIGIO_200))
        for i in range(3):
            y = sopra + altezza * i / 2
            p.drawLine(0, int(y), int(w), int(y))
        ogni = 1 if n <= 12 else -(-n // 8)

        def scrivi(t, cx, y, c, dim, grassetto=False):
            f = QFont(self.font())
            f.setPixelSize(int(dim * 1.15))
            f.setWeight(QFont.Weight.ExtraBold if grassetto else QFont.Weight.DemiBold)
            fm = QFontMetricsF(f)
            p.setFont(f)
            p.setPen(QColor(c))
            p.drawText(QRectF(cx - fm.horizontalAdvance(t) / 2, y, fm.horizontalAdvance(t) + 2, fm.height()), t)

        p.setPen(Qt.PenStyle.NoPen)
        for i, v in enumerate(valori):
            alto = altezza * (v / massimo)
            x = slot * i + spazio / 2
            top = base - alto
            if alto > 0:
                r = min(4.0, alto, larg / 2)
                path = QPainterPath()
                path.moveTo(x, base)
                path.lineTo(x, top + r)
                path.quadTo(x, top, x + r, top)
                path.lineTo(x + larg - r, top)
                path.quadTo(x + larg, top, x + larg, top + r)
                path.lineTo(x + larg, base)
                path.closeSubpath()
                p.fillPath(path, colore_sel if self.scelto == i else colore)
            if n <= 12 and v > 0:
                scrivi(_compatto(v), x + larg / 2, max(top - 17, 0), colore_sel.name(), 9, True)
            if i % ogni == 0 or i == n - 1:
                scrivi(self.gruppi[i].etichetta, x + larg / 2, h - 18, GRIGIO_500, 10)
        p.end()


def _riepilogo(etichetta, valore, colore):
    k, v = card(margini=(16, 14, 16, 14), spazio=2)
    barra = QWidget()
    barra.setFixedSize(34, 4)
    barra.setStyleSheet(f"background:{colore}; border-radius:2px;")
    v.addWidget(barra)
    v.addSpacing(6)
    e = QLabel(etichetta)
    e.setStyleSheet(f"color:{GRIGIO_500}; font-size:10.5px; font-weight:800; letter-spacing:.5px;")
    v.addWidget(e)
    l = QLabel(valore)
    l.setStyleSheet(f"color:{NAVY}; font-size:20px; font-weight:800;")
    v.addWidget(l)
    return k


class PaginaAndamento(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Andamento"))
        self.l_sotto.setText(T("Fatturato e commissioni"))
        self.periodo, self.metrica = "mesi", "commissioni"
        self.anno = date.today().year
        self.scelto = None

    def _gruppi(self):
        a = self.ctx.archivio
        cfg = self.ctx.impostazioni.commissione
        perc = {c.id: c.commissionePerc for c in a.clienti}
        dati = [(datetime.fromtimestamp(p.data / 1000), p.totale, commissione_preventivo(p, perc.get(p.clienteId, -1),
                                                                                         cfg))
                for p in a.preventivi]

        def somma(g, d):
            g.fatturato += d[1]
            g.commissioni += d[2]
            g.n += 1

        if self.periodo == "giorni":
            oggi = date.today()
            giorni = [oggi - timedelta(days=i) for i in range(29, -1, -1)]
            gruppi = [_Gruppo(f"{g.month}/{g.day}" if LINGUA == "zh" else f"{g.day:02d}/{g.month:02d}") for g in giorni]
            indice = {g: i for i, g in enumerate(giorni)}
            for d in dati:
                i = indice.get(d[0].date())
                if i is not None:
                    somma(gruppi[i], d)
            return gruppi
        if self.periodo == "mesi":
            gruppi = [_Gruppo(m) for m in MESI_BREVI]
            for d in dati:
                if d[0].year == self.anno:
                    somma(gruppi[d[0].month - 1], d)
            return gruppi
        if not dati:
            return [_Gruppo(str(date.today().year))]
        a_min, a_max = min(d[0].year for d in dati), max(d[0].year for d in dati)
        gruppi = [_Gruppo(str(x)) for x in range(a_min, a_max + 1)]
        for d in dati:
            somma(gruppi[d[0].year - a_min], d)
        return gruppi

    def _cambia(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.scelto = None
        self.aggiorna()

    def _scegli(self, i):
        self.scelto = None if self.scelto == i else i
        self.aggiorna()

    def riempi(self):
        gruppi = self._gruppi()
        tot_f = sum(g.fatturato for g in gruppi)
        tot_c = sum(g.commissioni for g in gruppi)
        tot_n = sum(g.n for g in gruppi)
        anno_ora = date.today().year
        sel = gruppi[self.scelto] if self.scelto is not None and self.scelto < len(gruppi) else None

        w, (sx, dx) = colonne(5, 7)
        s = Scelta([("giorni", T("Giorni")), ("mesi", T("Mesi")), ("anni", T("Anni"))], self.periodo)
        s.cambiata.connect(lambda v: self._cambia(periodo=v))
        sx.addWidget(s)
        h = QHBoxLayout()
        if self.periodo == "mesi":
            h.addWidget(mini("indietro", T("Anno precedente"), lambda: self._cambia(anno=self.anno - 1)))
            l = QLabel(str(self.anno))
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.setStyleSheet(f"color:{NAVY}; font-size:18px; font-weight:800;")
            h.addWidget(l, 1)
            avanti = mini("avanti", T("Anno successivo"), lambda: self._cambia(anno=self.anno + 1),
                          NAVY if self.anno < anno_ora else GRIGIO_300)
            avanti.setEnabled(self.anno < anno_ora)
            h.addWidget(avanti)
        else:
            l = QLabel(T("Ultimi 30 giorni") if self.periodo == "giorni" else T("Tutti gli anni"))
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.setStyleSheet(f"color:{GRIGIO_500}; font-size:13.5px; font-weight:700; padding:8px 0;")
            h.addWidget(l, 1)
        sx.addLayout(h)
        for coppia in (((T("COMMISSIONI"), euro(tot_c), VERDE), (T("FATTURATO"), euro(tot_f), ACCENTO)),
                       ((T("PREVENTIVI"), str(tot_n), NAVY_3),
                        (T("COMM. MEDIA"), euro(tot_c / tot_n if tot_n else 0), AMBRA))):
            r = QHBoxLayout()
            r.setSpacing(12)
            for x in coppia:
                r.addWidget(_riepilogo(*x), 1)
            sx.addLayout(r)
        k, v = card(margini=(16, 14, 16, 14), spazio=2)
        if sel is None:
            t = QLabel(T("Fai clic su una barra per vedere il dettaglio del periodo."))
            t.setWordWrap(True)
            t.setStyleSheet(f"color:{GRIGIO_500}; font-size:12.5px; font-weight:600;")
            v.addWidget(t)
        else:
            for testo, stile in ((sel.etichetta, f"color:{NAVY}; font-size:15px; font-weight:800;"),
                                 (T("Commissioni: {0}", euro(sel.commissioni)), f"color:{VERDE_SCURO}; font-weight:700;"),
                                 (T("Fatturato: {0}", euro(sel.fatturato)), f"color:{ACCENTO_SCURO}; font-weight:700;"),
                                 (T("Preventivi: {0}", sel.n), f"color:{GRIGIO_500}; font-weight:700;")):
                t = QLabel(testo)
                t.setStyleSheet(stile)
                v.addWidget(t)
        sx.addWidget(k)

        m = Scelta([("commissioni", T("Commissioni")), ("fatturato", T("Fatturato"))], self.metrica)
        m.cambiata.connect(lambda v: self._cambia(metrica=v))
        dx.addWidget(m)
        k, v = card(margini=(14, 14, 14, 14))
        if all(g.n == 0 for g in gruppi):
            t = QLabel(T("Nessun preventivo in questo periodo."))
            t.setAlignment(Qt.AlignmentFlag.AlignCenter)
            t.setMinimumHeight(200)
            t.setStyleSheet(f"color:{GRIGIO_500}; font-weight:600;")
            v.addWidget(t)
        else:
            g = Grafico()
            g.setMinimumHeight(340)
            g.imposta(gruppi, self.metrica == "commissioni", self.scelto)
            g.scelta.connect(self._scegli)
            v.addWidget(g)
        dx.addWidget(k)
        self.corpo.addWidget(w)


# ───────────────────────── impostazioni ─────────────────────────

NOMI_FILE = {CLIENTI: "clienti.json", PREVENTIVI: "preventivi.json"}


def _descrizione(testo):
    l = QLabel(testo)
    l.setWordWrap(True)
    l.setStyleSheet(f"color:{GRIGIO_500}; font-size:12.5px; font-weight:600;")
    return l


class _Tendina(QComboBox):
    """La rotella scorre la pagina, non cambia la scelta."""

    def wheelEvent(self, e):
        e.ignore()


class PaginaImpostazioni(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Impostazioni"))
        self.l_sotto.setText(T("Google Drive, commissione, listino, file e intestazione del PDF"))
        c = ctx.impostazioni.commissione
        self.perc = Campo(T("Percentuale predefinita (%)"), percentuale(c.percentuale_default)
                          if c.percentuale_default > 0 else "", suggerimento=T("es. 5"), numeri=True)
        self.base = c.base_calcolo
        self.campi = {}
        it = ctx.impostazioni.intestazione.per_json()
        for chiave, et, maiusc, righe in (
                ("ragioneSociale", T("Ragione sociale / Nome"), False, 1), ("indirizzo", T("Indirizzo (via e civico)"), False, 1),
                ("cap", T("CAP"), False, 1), ("provincia", T("Prov."), True, 1), ("citta", T("Città"), False, 1),
                ("piva", T("Partita IVA"), False, 1), ("codiceFiscale", T("Codice fiscale"), True, 1),
                ("telefono", T("Telefono"), False, 1), ("email", T("Email"), False, 1), ("pec", T("PEC"), False, 1),
                ("sito", T("Sito web"), False, 1), ("iban", T("IBAN (nel PDF, sotto «Pagamento»)"), True, 1),
                ("noteFooter", T("Nota in fondo al PDF (es. condizioni)"), False, 2)):
            self.campi[chiave] = Campo(et, str(it.get(chiave) or ""), righe=righe, maiuscolo=maiusc)
        # commissione e intestazione si costruiscono una volta sola (i campi non si perdono); le card dei file si
        # rifanno a ogni aggiornamento
        # stesso ordine di tk-note: Google Drive e «In coppia» in alto a sinistra, poi le card del programma
        w, (sx, dx) = colonne(1, 1)
        self.box_su = QVBoxLayout()
        self.box_su.setSpacing(12)
        sx.addLayout(self.box_su)
        sx.addWidget(self._card_commissione())
        sx.addWidget(self._card_lingua())
        self.box_listino = QVBoxLayout()
        sx.addLayout(self.box_listino)
        self.box_campi = QVBoxLayout()
        sx.addLayout(self.box_campi)
        self._ordine_campi = None  # tutti i dati fra cui scegliere, nell'ordine sullo schermo
        self._agg_campi = None  # la scelta mostrata: se ne arriva una dall'altro dispositivo, la card si rifà
        self.box_dati = QVBoxLayout()
        self.box_dati.setSpacing(12)
        dx.addLayout(self.box_dati)
        dx.addWidget(self._card_intestazione())
        self.corpo.addWidget(w)
        self.corpo.addStretch(1)

    def aggiorna(self):
        from tkclienti.comuni import svuota
        imp = self.ctx.impostazioni
        v = imp.value("intestazione_arrivata", False)
        if v is True or str(v).lower() == "true":
            # intestazione o commissione arrivate da un altro dispositivo: i campi mostrano quelle
            imp.setValue("intestazione_arrivata", False)
            it = imp.intestazione.per_json()
            for k, c in self.campi.items():
                c.imposta(str(it.get(k) or ""))
        svuota(self.box_su)
        svuota(self.box_listino)
        svuota(self.box_campi)
        svuota(self.box_dati)
        self.riempi()
        self.sporca = False

    def riempi(self):
        drive = self.ctx.impostazioni.drive
        self.box_listino.addWidget(self._card_listino())
        self.box_campi.addWidget(self._card_campi_listino())
        self.box_su.addWidget(self._card_drive())
        from tkclienti.coppia import card_in_coppia
        self.box_su.addWidget(card_in_coppia(self.ctx))
        dx = self.box_dati
        dx.addWidget(self._card_dati(CLIENTI, T("Clienti"), T("Si sincronizzano da soli con Google Drive. Qui importi un file "
                                                         "di clienti o ne esporti una copia.") if drive else
                                     T("File con la tua anagrafica clienti e l'intestazione dei PDF. "
                                     "Lo stesso file collegato nell'app del telefono: i dati restano uguali sui due."),
                                     "persone", ACCENTO,
                                     (T("Clienti nel computer"), str(len(self.ctx.archivio.clienti)))))
        dx.addWidget(self._card_dati(PREVENTIVI, T("Preventivi"), T("Si sincronizzano da soli con Google Drive, con le righe "
                                                               "e i movimenti di magazzino. Qui importi un file o ne "
                                                               "esporti una copia.") if drive else
                                     T("File con i tuoi preventivi, le righe e i movimenti di "
                                     "magazzino. Tienilo nel TUO spazio cloud personale."),
                                     "preventivo", VERDE,
                                     (T("Preventivi nel computer"), str(len(self.ctx.archivio.preventivi)))))
        if not drive:
            dx.addWidget(self._card_cartella())

    # ───────────────────────── Google Drive ─────────────────────────
    def _card_drive(self):
        ctx = self.ctx
        imp, r = ctx.impostazioni, ctx.regista
        k, v = card()
        v.addLayout(titolo_card("Google Drive", "nuvola", ACCENTO))
        if not imp.drive:
            v.addWidget(_descrizione(T("I tuoi dati uguali su tutti i computer e i telefoni, e al sicuro se cambi "
                                     "computer. Si sincronizzano da soli.")))
            v.addWidget(pulsante(T("Collega Google Drive"), ctx.collega_drive, "nuvola", "accento", "#ffffff"))
            return k

        def intero(chiave):
            try:
                return int(imp.value(chiave, 0) or 0)
            except (TypeError, ValueError):
                return 0
        v.addWidget(_descrizione(T("Clienti, preventivi, listino e intestazione si sincronizzano da soli.")))
        if imp.drive_account:
            v.addWidget(info_riga(T("Account"), imp.drive_account))
        from tkclienti import cartella_drive
        v.addWidget(info_riga(T("Cartella"), cartella_drive.nome_cartella(imp)))
        v.addWidget(info_riga(T("Stato"), T("Sto sincronizzando…") if r.in_corso else (r.esito or "—")))
        ultima = intero("drive_ultima")
        v.addWidget(info_riga(T("Ultima volta"), nuvola.data_ora_coppia(ultima) if ultima else "—"))
        altri, ultimo = intero("drive_altri"), intero("drive_ultimo_altri")
        v.addWidget(info_riga(T("Altri dispositivi"), T("nessuno: collega gli altri con la stessa email") if altri == 0 else
                              f"{altri}" + (T(", ultimo invio {0}", nuvola.data_ora_coppia(ultimo)) if ultimo else "")))
        if r.da_ricollegare:
            v.addWidget(pulsante(T("Ricollega Google Drive"), ctx.collega_drive, "collega", "accento", "#ffffff"))
        b = QHBoxLayout()
        b.setSpacing(8)
        b.addWidget(pulsante(T("Sincronizza adesso"), r.subito, "aggiorna", "accento", "#ffffff", T("Sincronizza adesso (F5)")))
        b.addWidget(pulsante(T("Scollega"), lambda: ctx.scollega_drive(False), "chiudi", ""))
        v.addLayout(b)
        v.addWidget(pulsante(T("Scegli la cartella"), lambda: cartella_drive.scegli_cartella(ctx), "cartella", ""))
        v.addWidget(pulsante(T("Scollega e cancella i dati su Google Drive"), lambda: ctx.scollega_drive(True), "cestino",
                             "", ROSSO))
        if r.in_corso:
            for w in k.findChildren(QWidget):
                if hasattr(w, "clicked"):
                    w.setEnabled(False)
        return k

    def _importa(self, d):
        percorso, _ = QFileDialog.getOpenFileName(self.ctx.finestra, T("Importa il file {0}", NOMI_FILE[d]),
                                                  self._cartella(), T("File JSON (*.json);;Tutti i file (*)"))
        if not percorso:
            return
        self._ricorda(percorso)
        if not conferma(self.ctx.finestra, T("Importare «{0}»?", os.path.basename(percorso)),
                        T("I dati del computer di questo tipo verranno SOSTITUITI con quelli del file, anche sugli altri "
                        "dispositivi collegati a Google Drive."), si=T("Importa"), tipo="domanda"):
            return

        def lavoro():
            with open(percorso, "rb") as fh:
                return self.ctx.sincronia.importa_byte(d, fh.read())
        self._prova(lavoro, T("Importo il file"))
        self.ctx.regista.fra_poco()

    def _esporta(self, d):
        percorso, _ = QFileDialog.getSaveFileName(self.ctx.finestra, T("Esporta il file {0}", NOMI_FILE[d]),
                                                  os.path.join(self._cartella(), NOMI_FILE[d]), T("File JSON (*.json)"))
        if not percorso:
            return
        self._ricorda(percorso)
        try:
            with open(percorso, "wb") as fh:
                fh.write(self.ctx.sincronia.contenuto(d).byte)
            self.ctx.avvisa(T("Copia salvata: {0}", os.path.basename(percorso)))
        except OSError as e:
            self.ctx.scrivi_log(f"esportazione: {e!r}")
            avviso(self.ctx.finestra, T("Non sono riuscito a salvare il file: scegli un'altra cartella."), T("Non riuscito"),
                   "errore")

    # ───────────────────────── lavori in sottofondo ─────────────────────────
    def _prova(self, lavoro, titolo, finestra=True):
        def fatto(e):
            if e is None:
                return
            if finestra:
                avviso(self.ctx.finestra, e.messaggio, T("Fatto") if e.ok else T("Non riuscito"), "ok" if e.ok else "errore")
            else:
                self.ctx.avvisa(e.messaggio)
            self.aggiorna()
        self.ctx.lavoro(lavoro, fatto, titolo)

    # ───────────────────────── commissione ─────────────────────────
    def _card_commissione(self):
        k, v = card()
        v.addLayout(titolo_card(T("Commissione agente"), "percentuale", VERDE))
        v.addWidget(self.perc)
        v.addWidget(_descrizione(T("Vale per tutti i clienti. Per un cliente con una percentuale diversa la imposti "
                                 "nella sua scheda.")))
        v.addSpacing(6)
        v.addWidget(titolo_sezione(T("Calcola la commissione su")))
        s = Scelta([(BASE_IMPONIBILE, T("Imponibile netto")), (BASE_TOTALE, T("Totale IVA inclusa"))], self.base, ACCENTO)
        s.cambiata.connect(lambda x: setattr(self, "base", x))
        v.addWidget(s)
        v.addSpacing(4)
        v.addWidget(pulsante(T("Salva commissione"), self._salva_commissione, "spunta", "accento", "#ffffff"))
        return k

    def _salva_commissione(self):
        self.ctx.impostazioni.salva_commissione(ConfigCommissione(leggi_numero(self.perc.testo()), self.base))
        self.ctx.regista.fra_poco()
        self.ctx.avvisa(T("Commissione salvata"))

    # ───────────────────────── lingua ─────────────────────────
    def _card_lingua(self):
        k, v = card()
        v.addLayout(titolo_card(T("Lingua"), "sito", ACCENTO))
        tendina = _Tendina()
        for codice, nome in (("auto", T("Automatica")),) + lingua.LINGUE:
            tendina.addItem(nome, codice)
        tendina.setCurrentIndex(max(0, tendina.findData(lingua.scelta())))
        tendina.activated.connect(lambda _: self._cambia_lingua(tendina.currentData()))
        v.addWidget(tendina)
        v.addWidget(_descrizione(T("Automatica = la stessa del computer")))
        return k

    def _cambia_lingua(self, codice):
        if codice == lingua.scelta():
            return
        lingua.scegli(codice)
        # il messaggio già nella lingua scelta: i testi cambiano alla prossima apertura
        avviso(self.ctx.finestra, lingua.in_lingua("La lingua cambia alla prossima apertura di tk-clienti.",
                                                   lingua.effettiva(codice)), tipo="ok")

    # ───────────────────────── intestazione ─────────────────────────
    def _card_intestazione(self):
        k, v = card()
        v.addLayout(titolo_card(T("La tua attività (intestazione dei PDF)"), "pdf", ROSSO))
        v.addWidget(_descrizione(T("I dati della TUA attività: in cima e in fondo ai preventivi. Si "
                                 "sincronizzano con gli altri dispositivi e con tk-note, dove escono nelle stampe "
                                 "delle schede.")))
        c = self.campi
        for x in (c["ragioneSociale"], c["indirizzo"], griglia_campi([c["cap"], c["provincia"]]), c["citta"],
                  griglia_campi([c["piva"], c["codiceFiscale"]]), griglia_campi([c["telefono"], c["email"]]),
                  griglia_campi([c["pec"], c["sito"]]), c["iban"], c["noteFooter"]):
            v.addWidget(x)
        v.addWidget(pulsante(T("Salva intestazione"), self._salva_intestazione, "spunta", "accento", "#ffffff"))
        return k

    def _salva_intestazione(self):
        j = {k: c.testo().strip() for k, c in self.campi.items()}
        j["provincia"] = j.get("provincia", "").upper()
        self.ctx.impostazioni.salva_intestazione(Intestazione.da_json(j))
        self.ctx.sincronia.pianifica(CLIENTI)  # l'intestazione viaggia nel file dei clienti e con Google Drive
        self.ctx.regista.fra_poco()
        self.ctx.avvisa(T("Intestazione salvata"))

    # ───────────────────────── file collegati ─────────────────────────
    def _testa_file(self, v, titolo, descrizione, icona, colore, d):
        v.addLayout(titolo_card(titolo, icona, colore))
        v.addWidget(_descrizione(descrizione))
        if d in self.ctx.sincronia.occupati:
            l = QLabel(T("Sto lavorando sul file…"))
            l.setStyleSheet(f"color:{colore}; font-size:12.5px; font-weight:800;")
            v.addWidget(l)

    def _interruttore(self, d):
        cfg = self.ctx.impostazioni.file(d)
        c = QCheckBox(T("Sincronizzazione automatica"))
        c.setChecked(cfg.abilitato)
        c.setStyleSheet(f"QCheckBox {{ color:{NAVY}; font-size:13.5px; font-weight:700; }}")

        def cambia(si):
            cfg.abilitato = bool(si)
            self.ctx.impostazioni.salva_file(d, cfg)
        c.toggled.connect(cambia)
        return c

    def _cartella(self):
        return self.ctx.impostazioni.value("cartella_file", "") or cartella_documenti_utente()

    def _ricorda(self, percorso):
        self.ctx.impostazioni.setValue("cartella_file", os.path.dirname(percorso))

    def _card_listino(self):
        s = self.ctx.sincronia
        cfg = self.ctx.impostazioni.file(LISTINO)
        occupato = LISTINO in s.occupati
        n = self.ctx.archivio.n_articoli
        k, v = card()
        self._testa_file(v, T("Listino prodotti"), T("Foglio di calcolo (.xlsx) o CSV nella cartella di Dropbox, Google "
                                                "Drive o OneDrive del computer. Lo modifichi con Excel, tk-clienti lo "
                                                "rilegge da solo."), "magazzino", AMBRA, LISTINO)
        if cfg.collegato:
            v.addWidget(info_riga(T("File"), cfg.nome))
            v.addWidget(info_riga(T("Ultimo aggiornamento"), data_ora(cfg.ultimo) if cfg.ultimo > 0 else "—"))
            v.addWidget(info_riga(T("Articoli nel computer"), str(n)))
            v.addWidget(self._interruttore(LISTINO))
            b = QHBoxLayout()
            b.setSpacing(8)
            if cfg.nome.lower().endswith(".xlsx"):
                b.addWidget(pulsante(T("Carica nel file ora"), lambda: self._prova(lambda: s.salva(LISTINO),
                                                                                T("Scrivo il listino")),
                                     "carica", "accento", "#ffffff"))
            b.addWidget(pulsante(T("Scarica dal file"), lambda: self._prova(s.listino_da_file, T("Leggo il listino")),
                                 "scarica", "", AMBRA_SCURO))
            v.addLayout(b)
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Cambia file collegato"), self._collega_listino, "scambia", ""))
            b.addWidget(pulsante(T("Scollega il file"), lambda: self._scollega(LISTINO), "chiudi", "", ROSSO))
            v.addLayout(b)
        else:
            v.addWidget(pulsante(T("Collega file esistente"), self._collega_listino, "collega", "accento", "#ffffff"))
        self._altri_listini(v)
        if n > 0:
            v.addWidget(pulsante(T("Svuota magazzino ({0} articoli)", n), self._svuota_magazzino, "cestino", "", ROSSO))
        for w in k.findChildren(QWidget):
            if occupato and hasattr(w, "clicked"):
                w.setEnabled(False)
        return k

    # ───────────────────────── dati degli articoli ─────────────────────────

    def _campi_in_ordine(self):
        """Prima quelli scelti (nel loro ordine), poi gli altri; le colonne nuove arrivano in fondo da sole."""
        from tkclienti.campi_listino import campi_disponibili, campi_scelti
        imp = self.ctx.impostazioni
        if imp.agg_listino != self._agg_campi:
            self._agg_campi, self._ordine_campi = imp.agg_listino, None
        tutti = campi_disponibili(imp.colonne_listino)
        prima = self._ordine_campi or campi_scelti(imp.campi_listino)
        return [k for k in prima if k in tutti] + [k for k in tutti if k not in prima]

    def _salva_campi(self, ordine, accesi):
        self._ordine_campi = ordine
        self.ctx.impostazioni.salva_campi_listino([k for k in ordine if k in accesi])
        self._rifai_campi()

    def _rifai_campi(self):
        """Dopo ogni modifica qui: la card si ridisegna e la scelta va anche sugli altri dispositivi."""
        from tkclienti.comuni import svuota
        self._agg_campi = self.ctx.impostazioni.agg_listino
        self.ctx.regista.fra_poco()
        svuota(self.box_campi)
        self.box_campi.addWidget(self._card_campi_listino())

    def _card_campi_listino(self):
        from tkclienti.campi_listino import campi_scelti, e_colonna, nome_campo_listino
        from tkclienti.comuni import pilla
        imp = self.ctx.impostazioni
        ordine = self._campi_in_ordine()
        accesi = set(campi_scelti(imp.campi_listino))
        k, v = card()
        v.addLayout(titolo_card(T("Dati degli articoli"), "lista", AMBRA))
        v.addWidget(descrizione(T("Scegli quali dati del listino vedere e in che ordine: valgono per il Magazzino, la "
                                "scheda dell'articolo, la ricerca nel preventivo e il PDF. Le frecce cambiano "
                                "l'ordine. Le colonne in più dei listini che carichi (Marca, Modello…) compaiono qui "
                                "da sole.")))

        def sposta(i, d):
            o = list(ordine)
            o.insert(i + d, o.pop(i))
            self._salva_campi(o, accesi)

        def accendi(chiave, si):
            a = set(accesi)
            if si:
                a.add(chiave)
            elif len(a) > 1:
                a.discard(chiave)
            else:
                self.ctx.avvisa(T("Lascia almeno un dato acceso"))
            self._salva_campi(ordine, a)

        def togli(chiave):
            nome = nome_campo_listino(chiave)
            if not conferma(self.ctx.finestra, T("Togliere «{0}» dall'elenco?", nome),
                            T("Torna da sola se la ritrovo in un listino che carichi. I dati degli articoli non cambiano."),
                            si=T("Togli")):
                return
            imp.togli_colonna_listino(nome)
            self._ordine_campi = [x for x in ordine if x != chiave]
            self._rifai_campi()

        for i, chiave in enumerate(ordine):
            r = QHBoxLayout()
            r.setSpacing(6)
            su = mini("su", T("Più su"), lambda _=False, i=i: sposta(i, -1))
            su.setEnabled(i > 0)
            r.addWidget(su)
            giu = mini("giu", T("Più giù"), lambda _=False, i=i: sposta(i, 1))
            giu.setEnabled(i < len(ordine) - 1)
            r.addWidget(giu)
            c = QCheckBox(nome_campo_listino(chiave))
            c.setChecked(chiave in accesi)
            c.setStyleSheet(f"font-size:14px; font-weight:700; color:{NAVY if chiave in accesi else GRIGIO_500};")
            c.toggled.connect(lambda si, x=chiave: accendi(x, si))
            r.addWidget(c, 1)
            if e_colonna(chiave):
                r.addWidget(pilla(T("dal file"), AMBRA_SCURO))
                r.addWidget(mini("chiudi", T("Togli dall'elenco"), lambda _=False, x=chiave: togli(x), GRIGIO_500))
            v.addLayout(r)
        b = QHBoxLayout()

        def di_serie():
            imp.salva_campi_listino([])
            self._ordine_campi = None
            self._rifai_campi()
        b.addWidget(pulsante(T("Torna a quelli di serie"), di_serie, "ripristina", ""))
        b.addStretch(1)
        v.addLayout(b)
        return k

    def _altri_listini(self, v):
        """Listini in più (per esempio i nuovi dei fornitori): ognuno coi suoi articoli, accanto al principale."""
        from tkclienti.modelli import nome_altro_listino
        l = self.ctx.archivio.altri_listini()
        v.addSpacing(6)
        v.addWidget(etichetta(T("ALTRI LISTINI"), "titolosezione"))
        v.addWidget(descrizione(T("Hai un altro listino (per esempio i prezzi nuovi di un fornitore)? Aggiungilo: i suoi "
                                "articoli si sommano a quelli che hai già.") if not l else
                                T("Per aggiornarne uno, aggiungi di nuovo il file con lo stesso nome.")))
        for origine, n in l:
            r = QHBoxLayout()
            r.setSpacing(8)
            t = QLabel(nome_altro_listino(origine))
            t.setTextFormat(Qt.TextFormat.PlainText)
            t.setStyleSheet("font-size:14px; font-weight:700;")
            r.addWidget(t, 1)
            r.addWidget(etichetta(T("{0} articoli", n), "piccolo"))
            r.addWidget(mini("cestino", T("Togli questo listino"), lambda _=False, o=origine, x=n: self._togli_listino(o, x),
                             ROSSO))
            v.addLayout(r)
        b = QHBoxLayout()
        b.addWidget(pulsante(T("Aggiungi un altro listino"), self._aggiungi_listino, "piu", "", AMBRA_SCURO))
        b.addStretch(1)
        v.addLayout(b)

    def _aggiungi_listino(self):
        percorso, _ = QFileDialog.getOpenFileName(self.ctx.finestra, T("Aggiungi un altro listino"), self._cartella(),
                                                  T("Listino (*.xlsx *.csv);;Tutti i file (*)"))
        if not percorso:
            return
        self._ricorda(percorso)
        nome = os.path.basename(percorso)
        lettura = nome if nome.lower().endswith(".xlsx") else "file.csv"

        def lavoro():
            with open(percorso, "rb") as fh:
                dati = fh.read()
            return self.ctx.sincronia.importa_altro_listino(dati, lettura, os.path.splitext(nome)[0])
        self._prova(lavoro, T("Aggiungo il listino"))

    def _togli_listino(self, origine, n):
        from tkclienti.modelli import nome_altro_listino
        if not conferma(self.ctx.finestra, T("Togliere «{0}»?", nome_altro_listino(origine)),
                        T("Vanno via i suoi {0} articoli. Gli altri listini e gli articoli aggiunti a mano "
                          "restano. I preventivi già fatti non cambiano.", n), si=T("Togli"), tipo="cestino"):
            return
        tolti = self.ctx.archivio.togli_altro_listino(origine)
        self.ctx.avvisa(T("Listino tolto ({0} articoli)", tolti))
        self.aggiorna()

    def _collega_listino(self):
        percorso, _ = QFileDialog.getOpenFileName(self.ctx.finestra, T("Collega il file del listino"), self._cartella(),
                                                  T("Listino (*.xlsx *.csv);;Tutti i file (*)"))
        if not percorso:
            return
        self._ricorda(percorso)
        self._prova(lambda: self.ctx.sincronia.collega_listino(percorso), T("Collego il listino"))

    def _svuota_magazzino(self):
        n = self.ctx.archivio.n_articoli
        if not conferma(self.ctx.finestra, T("Svuotare il magazzino?"),
                        T("Cancella tutti i {0} articoli dal computer. Clienti e preventivi non si toccano. "
                          "Puoi ricaricare i prodotti dal file del listino.", n), si=T("Svuota"), tipo="cestino"):
            return
        self.ctx.archivio.elimina_tutti_articoli()
        self.ctx.avvisa(T("Magazzino svuotato"))
        self.aggiorna()

    def _scollega(self, d):
        self.ctx.impostazioni.scollega(d)
        self.ctx.avvisa(T("File scollegato: i dati restano nel computer"))
        self.aggiorna()

    def _card_dati(self, d, titolo, descrizione, icona, colore, contatore):
        s = self.ctx.sincronia
        cfg = self.ctx.impostazioni.file(d)
        occupato = d in s.occupati
        k, v = card()
        self._testa_file(v, titolo, descrizione, icona, colore, d)
        if self.ctx.impostazioni.drive:
            v.addWidget(info_riga(*contatore))
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Importa"), lambda: self._importa(d), "scarica", "", colore))
            b.addWidget(pulsante(T("Esporta"), lambda: self._esporta(d), "carica", ""))
            v.addLayout(b)
        elif cfg.collegato:
            v.addWidget(info_riga(T("File"), cfg.nome))
            v.addWidget(info_riga(T("Ultimo salvataggio"), data_ora(cfg.ultimo) if cfg.ultimo > 0 else "—"))
            v.addWidget(info_riga(*contatore))
            v.addWidget(self._interruttore(d))
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Carica nel file ora"), lambda: self._prova(lambda: s.salva(d), T("Salvo il file")),
                                 "carica", "accento", "#ffffff"))
            b.addWidget(pulsante(T("Scarica dal file"), lambda: self._scarica(d), "scarica", "", colore))
            v.addLayout(b)
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Cambia file collegato"), lambda: self._collega_esistente(d), "scambia", ""))
            b.addWidget(pulsante(T("Scollega il file"), lambda: self._scollega(d), "chiudi", "", ROSSO))
            v.addLayout(b)
        else:
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Collega file esistente"), lambda: self._collega_esistente(d), "collega", "accento",
                                 "#ffffff"))
            b.addWidget(pulsante(T("Crea un file nuovo"), lambda: self._crea_nuovo(d), "piu", "", colore))
            v.addLayout(b)
        if occupato:
            for w in k.findChildren(QWidget):
                if hasattr(w, "clicked"):
                    w.setEnabled(False)
        return k

    def _collega_esistente(self, d):
        percorso, _ = QFileDialog.getOpenFileName(self.ctx.finestra, T("Collega il file {0}", NOMI_FILE[d]),
                                                  self._cartella(), T("File JSON (*.json);;Tutti i file (*)"))
        if not percorso:
            return
        self._ricorda(percorso)
        self._prova(lambda: self.ctx.sincronia.collega_esistente(d, percorso), T("Collego il file"))

    def _crea_nuovo(self, d):
        percorso, _ = QFileDialog.getSaveFileName(self.ctx.finestra, T("Crea il file {0}", NOMI_FILE[d]),
                                                  os.path.join(self._cartella(), NOMI_FILE[d]), T("File JSON (*.json)"))
        if not percorso:
            return
        self._ricorda(percorso)
        self._prova(lambda: self.ctx.sincronia.collega_nuovo(d, percorso), T("Creo il file"))

    def _scarica(self, d):
        cfg = self.ctx.impostazioni.file(d)
        cosa = (T("I clienti e l'intestazione del PDF del computer verranno SOSTITUITI. Articoli e preventivi restano.")
                if d == CLIENTI else
                T("Preventivi, righe e movimenti del computer verranno SOSTITUITI. Clienti e articoli restano."))
        if not conferma(self.ctx.finestra, T("Scaricare dal file?"), T("Legge «{0}». {1}", cfg.nome, cosa), si=T("Scarica")):
            return
        self._prova(lambda: self.ctx.sincronia.scarica(d), T("Leggo il file"))

    def _card_cartella(self):
        k, v = card()
        v.addLayout(titolo_card(T("Come funziona con il telefono"), "scambia", NAVY_3))
        v.addWidget(_descrizione(
            T("Metti i tre file in una cartella di Dropbox, Google Drive o OneDrive sincronizzata sul computer e "
            "collegali qui. Nell'app tk-clienti del telefono collega gli stessi file dal cloud: clienti, preventivi "
            "e listino restano uguali sui due.\n\nOgni modifica si salva nel file dopo 2 minuti (e sempre alla "
            "chiusura); quando torni sulla finestra tk-clienti rilegge i file se il telefono li ha cambiati. F5 "
            "sincronizza tutto subito.")))
        return k
