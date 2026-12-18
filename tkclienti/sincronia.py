"""Sincronizzazione dei tre file collegati, gemella di sincronia.dart dell'app per telefono:
 - LISTINO (articoli) → file Excel/CSV; si rilegge quando cambia e si riscrive l'Excel con gli articoli manuali
 - CLIENTI (+ intestazione PDF) → clienti.json
 - PREVENTIVI (+ righe + movimenti) → preventivi.json
Ogni modifica programma un salvataggio dopo 2 minuti (Dropbox/Drive finiscono di caricare il precedente); alla
chiusura si salva subito; quando si torna sulla finestra si scarica se il file è più nuovo.
Impronta SHA-256: se il contenuto non cambia non si riscrive (niente copie in conflitto).
Le funzioni bloccano finché il file non è letto o scritto: la finestra le chiama in un thread."""
import hashlib
import os
import threading
import time

from tkclienti.archivio import CLIENTI, LISTINO, PREVENTIVI, Avviso
from tkclienti.backup import (leggi_file_clienti, leggi_file_preventivi, serializza_clienti, serializza_preventivi)
from tkclienti.campi_listino import frase_colonne_nuove
from tkclienti.formati import adesso
from tkclienti.impostazioni import ConfigFile
from tkclienti.listino import hash_articoli, leggi_listino, scrivi_xlsx
from tkclienti.modelli import ORIGINE_LISTINO, da_altro_listino, origine_altro_listino
from tkclienti.lingua import T

RITARDO = 120  # secondi tra la modifica e il salvataggio
NOMI = {LISTINO: "Listino", CLIENTI: T("Clienti"), PREVENTIVI: T("Preventivi")}


class Esito:
    def __init__(self, ok, messaggio, conteggi=None):
        self.ok, self.messaggio, self.conteggi = ok, messaggio, conteggi or {}


class InfoFile:
    def __init__(self, percorso):
        st = os.stat(percorso)
        self.nome = os.path.basename(percorso)
        self.modificato = int(st.st_mtime * 1000)
        self.dimensione = st.st_size


def info_file(percorso):
    try:
        return InfoFile(percorso)
    except OSError:
        return None


def leggi_file(percorso):
    with open(percorso, "rb") as fh:
        return fh.read()


def scrivi_file(percorso, dati):
    """Scrive al posto del contenuto (stesso file: Dropbox e Drive lo trattano come una modifica, non come un file
    nuovo) e restituisce com'è il file dopo."""
    with open(percorso, "wb") as fh:
        fh.write(dati)
        fh.flush()
        os.fsync(fh.fileno())
    return info_file(percorso)


def frase_errore(frase, e):
    """Frase per chi usa il programma: il dettaglio tecnico mai, una frase nostra (Avviso) sì."""
    if isinstance(e, Avviso):
        return f"{frase} {e}"
    if isinstance(e, PermissionError):
        return T("{0} Il file è aperto in un altro programma o non si può scrivere: chiudilo e riprova.", frase)
    if isinstance(e, FileNotFoundError):
        return T("{0} Il file non c'è più: è stato spostato o cancellato? Collegalo di nuovo dalle Impostazioni.", frase)
    if isinstance(e, OSError):
        return T("{0} Il file non è raggiungibile: controlla che la cartella del cloud sia sincronizzata.", frase)
    return T("{0} Riprova; se succede ancora, scrivi a TecnikGeek.", frase)


class Sincronia:
    def __init__(self, archivio, impostazioni):
        self.archivio, self.impostazioni = archivio, impostazioni
        self._blocchi = {d: threading.Lock() for d in (LISTINO, CLIENTI, PREVENTIVI)}
        self._attese = {}  # dominio → istante della modifica
        self.occupati = set()
        self.on_stato = None  # f(): cambia «occupati»

    # ───────────────────────── fila per file ─────────────────────────
    def _in_fila(self, d, lavoro):
        with self._blocchi[d]:
            self.occupati.add(d)
            self._stato()
            try:
                return lavoro()
            finally:
                self.occupati.discard(d)
                self._stato()

    def _stato(self):
        if self.on_stato:
            try:
                self.on_stato()
            except Exception:  # noqa: BLE001
                pass

    # ───────────────────────── salvataggio programmato ─────────────────────────
    def pianifica(self, d):
        """Dopo una modifica: salva il file tra 2 minuti (le modifiche ravvicinate fanno un salvataggio solo)."""
        if self.impostazioni.file(d).collegato:
            self._attese[d] = time.time()

    @property
    def in_attesa(self):
        return bool(self._attese)

    def da_salvare(self, tutti=False):
        ora = time.time()
        return [d for d, t in list(self._attese.items()) if tutti or ora - t >= RITARDO]

    def salva_in_attesa(self, tutti=False):
        """Salva quello che aspettava da 2 minuti (o tutto, alla chiusura)."""
        for d in self.da_salvare(tutti):
            try:
                self.salva(d, forza=False)
            except Exception:  # noqa: BLE001
                pass

    def all_avvio(self):
        """Rilegge il listino se il file è cambiato, poi scarica clienti e preventivi se più nuovi."""
        try:
            self.listino_da_file(forza=False)
        except Exception:  # noqa: BLE001
            pass
        return self.in_primo_piano()

    def in_primo_piano(self):
        """Di nuovo sulla finestra: un telefono può aver salvato i file. Restituisce i messaggi da mostrare."""
        messaggi = []
        for d in (CLIENTI, PREVENTIVI):
            try:
                e = self.scarica_se_piu_nuovo(d)
                if e is not None:
                    messaggi.append(e.messaggio)
            except Exception:  # noqa: BLE001
                pass
        return messaggi

    # ───────────────────────── contenuti ─────────────────────────
    def contenuto(self, d):
        a = self.archivio
        if d == CLIENTI:
            return serializza_clienti(a.tutti_clienti(), self.impostazioni.intestazione)
        if d == PREVENTIVI:
            return serializza_preventivi(a.tutti_preventivi(), a.tutte_righe(), a.tutti_movimenti())
        raise ValueError("Il listino non è un file JSON")

    # ───────────────────────── scrittura ─────────────────────────
    def salva(self, d, forza=True):
        """Scrive il file del dominio. forza = anche con la sincronizzazione automatica spenta (pulsante)."""
        return self._in_fila(d, lambda: self._salva_listino(forza) if d == LISTINO else self._salva_json(d, forza))

    def _salva_json(self, d, forza):
        cfg = self.impostazioni.file(d)
        nome = NOMI[d]
        if not cfg.collegato:
            return Esito(False, f"File {nome.lower()} non collegato")
        if not cfg.abilitato and not forza:
            return Esito(False, f"Sincronizzazione {nome.lower()} spenta")
        # programma appena installato: non si cancella il file, prima lo si scarica
        if d == CLIENTI and not self.archivio.clienti:
            return Esito(False, T("Bloccato: nessun cliente nel computer. Usa «Scarica dal file» per riprenderli."))
        if d == PREVENTIVI and not self.archivio.preventivi and not self.archivio.tutti_movimenti():
            return Esito(False, T("Bloccato: nessun preventivo nel computer. Usa «Scarica dal file» per riprenderli."))
        self._attese.pop(d, None)
        c = self.contenuto(d)
        if c.hash == cfg.hash:
            cfg.ultimo = adesso()
            self.impostazioni.salva_file(d, cfg)
            return Esito(True, T("{0} già aggiornati", nome), c.conteggi)
        info = scrivi_file(cfg.percorso, c.byte)
        cfg.ultimo = info.modificato if info else adesso()
        cfg.hash = c.hash
        self.impostazioni.salva_file(d, cfg)
        return Esito(True, T("{0} salvati nel file", nome), c.conteggi)

    def _salva_listino(self, forza):
        cfg = self.impostazioni.file(LISTINO)
        if not cfg.collegato:
            return Esito(False, T("Nessun file del listino collegato"))
        if not cfg.abilitato and not forza:
            return Esito(False, T("Sincronizzazione del listino spenta"))
        self._attese.pop(LISTINO, None)
        # nel file del listino principale non finiscono gli articoli dei listini in più (hanno il loro file)
        articoli = [a for a in self.archivio.tutti_articoli() if not da_altro_listino(a.origine)]
        if not articoli:
            return Esito(False, T("Nessun articolo da scrivere"))
        if not cfg.nome.lower().endswith(".xlsx"):
            return Esito(False, T("Si può riscrivere solo un foglio di calcolo .xlsx: il CSV si aggiorna a mano"))
        h = hash_articoli(articoli)
        if h == cfg.hash:
            return Esito(True, T("Listino già aggiornato ({0} articoli)", len(articoli)), {"articoli": len(articoli)})
        info = scrivi_file(cfg.percorso, scrivi_xlsx(articoli))
        cfg.modificato = info.modificato if info else adesso()
        cfg.dimensione = info.dimensione if info else 0
        cfg.hash = h
        self.impostazioni.salva_file(LISTINO, cfg)
        return Esito(True, T("Foglio di calcolo aggiornato ({0} articoli)", len(articoli)), {"articoli": len(articoli)})

    # ───────────────────────── lettura ─────────────────────────
    def listino_da_file(self, forza=True):
        """Rilegge il listino dal file collegato; senza forza solo se il file è cambiato."""
        def lavoro():
            cfg = self.impostazioni.file(LISTINO)
            if not cfg.collegato:
                return Esito(False, T("Nessun file collegato"))
            if not cfg.abilitato and not forza:
                return Esito(True, T("Sincronizzazione spenta"))
            info = info_file(cfg.percorso)
            if info is None:
                return Esito(False, T("File del listino non raggiungibile"))
            if not forza and cfg.ultimo > 0:
                stessa_data = 0 < info.modificato <= cfg.modificato
                stessa_dim = info.dimensione > 0 and info.dimensione == cfg.dimensione
                if stessa_data and (stessa_dim or cfg.dimensione == 0):
                    return Esito(True, T("Listino già aggiornato"))
            esito = self._importa_listino(leggi_file(cfg.percorso), info.nome)
            cfg.nome, cfg.ultimo = info.nome, adesso()
            cfg.modificato, cfg.dimensione = info.modificato, info.dimensione
            self.impostazioni.salva_file(LISTINO, cfg)
            return esito
        return self._in_fila(LISTINO, lavoro)

    def _importa_listino(self, dati, nome, origine=ORIGINE_LISTINO):
        lettura = leggi_listino(dati, nome, self.archivio.articoli_per_codice(), origine)
        if not lettura.articoli and lettura.errori and not lettura.codici_visti:
            return Esito(False, lettura.errori[0])
        scritti = self.archivio.scrivi_listino(lettura.articoli)
        # le colonne in più mai viste (Marca, Modello…) entrano fra i dati da scegliere nelle Impostazioni
        avviso_colonne = frase_colonne_nuove(self.impostazioni.aggiungi_colonne_listino(lettura.colonne))
        # tolti solo gli articoli del listino spariti dal file; quelli aggiunti a mano restano
        tolti = 0
        if lettura.codici_visti and not lettura.errori:
            tolti = self.archivio.togli_listino_assenti(lettura.codici_visti, origine)
        if lettura.errori:
            return Esito(False, T("Aggiornato con avvisi: {0} righe ignorate ({1}){2}", len(lettura.errori), lettura.errori[0], avviso_colonne),
                         {"articoli": scritti, "righe": lettura.totali})
        return Esito(True, T("Listino aggiornato: {0} articoli su {1} righe{2}{3}", scritti, lettura.totali, T(", tolti {0} non più nel file", tolti) if tolti else '', avviso_colonne),
                     {"articoli": scritti, "righe": lettura.totali})

    def importa_listino_byte(self, dati, nome):
        """Listino scelto al volo (senza collegarlo): aggiorna o aggiunge gli articoli."""
        return self._in_fila(LISTINO, lambda: self._importa_listino(dati, nome))

    def importa_altro_listino(self, dati, nome_file, nome=None):
        """Un listino in più (per esempio quello nuovo di un fornitore): resta accanto agli altri col nome del file;
        reimportare un file con lo stesso nome aggiorna solo i suoi articoli."""
        nome = (nome or os.path.splitext(nome_file)[0]).strip() or "Listino"
        return self._in_fila(LISTINO, lambda: self._importa_listino(dati, nome_file, origine_altro_listino(nome)))

    def collega_listino(self, percorso):
        self.impostazioni.salva_file(LISTINO, ConfigFile(percorso, os.path.basename(percorso), True))
        return self.listino_da_file()

    def scarica(self, d):
        """Clienti o preventivi dal file collegato (sovrascrivono quelli del computer)."""
        return self._in_fila(d, lambda: self._scarica(d))

    def _scarica(self, d):
        cfg = self.impostazioni.file(d)
        if not cfg.collegato:
            return Esito(False, f"File {NOMI[d].lower()} non collegato")
        dati = leggi_file(cfg.percorso)
        esito = self.importa_byte(d, dati)
        if not esito.ok:
            return esito
        info = info_file(cfg.percorso)
        c = self.contenuto(d)
        # se nel computer è rimasto qualcosa in più del file, l'impronta resta quella del file: verrà salvato
        cfg.ultimo = info.modificato if info else adesso()
        cfg.hash = c.hash if esito.conteggi.get("tenuti") == 0 else hashlib.sha256(dati).hexdigest()
        self.impostazioni.salva_file(d, cfg)
        return esito

    def importa_byte(self, d, dati):
        """Contenuto di un file clienti/preventivi (anche scelto al volo)."""
        try:
            if d == CLIENTI:
                clienti, intestazione = leggi_file_clienti(dati)
                tenuti = self.archivio.sostituisci_clienti(clienti)
                if intestazione is not None:
                    self.impostazioni.salva_intestazione(intestazione)
                return Esito(True, T("Clienti ripresi dal file: {0}{1}", len(clienti), T(" (+ {0} che hanno preventivi nel computer)", tenuti) if tenuti else ''),
                             {"clienti": len(clienti), "tenuti": tenuti})
            prev, righe, mov = leggi_file_preventivi(dati)
            saltati = self.archivio.sostituisci_preventivi(prev, righe, mov)
            return Esito(True, T("Preventivi ripresi dal file: {0} ({1} righe){2}", len(prev), len(righe), T(" · {0} movimenti di articoli che qui non ci sono", saltati) if saltati else ''),
                         {"preventivi": len(prev), "righe": len(righe), "tenuti": 0})
        except Exception as e:  # noqa: BLE001
            return Esito(False, frase_errore(T("Non sono riuscito a riprendere i dati dal file."), e))

    def scarica_se_piu_nuovo(self, d):
        """Se il file è più nuovo e nel computer non ci sono modifiche da salvare, lo importa."""
        def lavoro():
            cfg = self.impostazioni.file(d)
            if not cfg.collegato or not cfg.abilitato:
                return None
            info = info_file(cfg.percorso)
            if info is None or info.modificato <= cfg.ultimo + 1000:
                return None
            locale = self.contenuto(d).hash
            if cfg.hash and locale != cfg.hash:
                return Esito(False, T("{0} del computer non ancora salvati: prima «Carica nel file ora», poi «Scarica dal file»", NOMI[d]))
            e = self._scarica(d)
            return Esito(True, T("{0} aggiornati dal file", NOMI[d]), e.conteggi) if e.ok else e
        return self._in_fila(d, lavoro)

    def collega_esistente(self, d, percorso):
        """Collega un file clienti/preventivi esistente; se nel computer non c'è niente lo importa subito."""
        cfg = self.impostazioni.file(d)
        cfg.percorso, cfg.nome, cfg.abilitato = percorso, os.path.basename(percorso) or f"{d}.json", True
        self.impostazioni.salva_file(d, cfg)
        vuoto = not self.archivio.clienti if d == CLIENTI else not self.archivio.preventivi
        if vuoto:
            return self.scarica(d)
        return Esito(True, T("File collegato. Usa «Scarica dal file» per prenderne i dati."))

    def collega_nuovo(self, d, percorso):
        """Collega un file nuovo e ci scrive i dati del computer."""
        cfg = self.impostazioni.file(d)
        cfg.percorso, cfg.nome, cfg.abilitato, cfg.hash = percorso, os.path.basename(percorso), True, ""
        self.impostazioni.salva_file(d, cfg)
        if d == CLIENTI and not self.archivio.clienti or d == PREVENTIVI and not self.archivio.preventivi:
            # file nuovo ma computer vuoto: si crea comunque, vuoto, così il telefono lo può collegare
            c = self.contenuto(d)
            info = scrivi_file(percorso, c.byte)
            cfg.ultimo, cfg.hash = (info.modificato if info else adesso()), c.hash
            self.impostazioni.salva_file(d, cfg)
            return Esito(True, f"File {NOMI[d].lower()} creato e collegato", c.conteggi)
        return self.salva(d)

    # ───────────────────────── tutto insieme (F5) ─────────────────────────
    def sincronizza_tutto(self):
        parti = []
        cl = self.impostazioni.file(LISTINO)
        if cl.collegato:
            letto = self.listino_da_file()
            parti.append(T("Listino: {0} articoli", letto.conteggi.get('articoli', 0)) if letto.ok
                         else T("Listino: {0}", letto.messaggio))
            if cl.nome.lower().endswith(".xlsx"):
                scritto = self.salva(LISTINO)
                if not scritto.ok:
                    parti.append(scritto.messaggio)
        for d in (CLIENTI, PREVENTIVI):
            if not self.impostazioni.file(d).collegato:
                continue
            giu = self.scarica_se_piu_nuovo(d)
            if giu is not None:
                parti.append(T("{0} scaricati", NOMI[d]) if giu.ok else giu.messaggio)
            su = self.salva(d)
            parti.append(f"{NOMI[d]}: ok" if su.ok else su.messaggio)
        return " · ".join(parti) if parti else T("Nessun file collegato: collegali dalle Impostazioni")
