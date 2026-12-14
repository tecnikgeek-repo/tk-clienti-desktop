"""Impostazioni di tk-clienti (impostazioni.dart): intestazione del PDF, commissione agente e i tre file collegati
(listino, clienti, preventivi). Sul computer un file collegato è un percorso nella cartella di Dropbox, Google Drive
o OneDrive: il programma del cloud lo porta sugli altri dispositivi, tk-clienti lo legge e lo scrive."""
import json
import secrets
import time

from tkclienti.archivio import CLIENTI, DOMINI, LISTINO, PREVENTIVI
from tkclienti.modelli import BASE_IMPONIBILE, ConfigCommissione, Intestazione

CHIAVI = {LISTINO: "file_listino", CLIENTI: "file_clienti", PREVENTIVI: "file_preventivi"}


class ConfigFile:
    """Un file collegato. ultimo = ultimo salvataggio (clienti, preventivi) o ultima importazione (listino);
    modificato e dimensione = com'era il file l'ultima volta che lo si è letto o scritto; hash = impronta SHA-256
    di quanto scritto l'ultima volta (se il contenuto non cambia non si riscrive: niente copie in conflitto)."""

    def __init__(self, percorso="", nome="", abilitato=False, ultimo=0, modificato=0, dimensione=0, hash=""):
        self.percorso, self.nome, self.abilitato = percorso, nome, abilitato
        self.ultimo, self.modificato, self.dimensione, self.hash = ultimo, modificato, dimensione, hash

    @property
    def collegato(self):
        return bool(self.percorso)

    def per_json(self):
        return {"percorso": self.percorso, "nome": self.nome, "abilitato": self.abilitato, "ultimo": self.ultimo,
                "modificato": self.modificato, "dimensione": self.dimensione, "hash": self.hash}

    @classmethod
    def da_json(cls, j):
        def n(k):
            v = j.get(k)
            return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
        return cls(str(j.get("percorso") or ""), str(j.get("nome") or ""), j.get("abilitato") is True, n("ultimo"),
                   n("modificato"), n("dimensione"), str(j.get("hash") or ""))


class _CampiListino:
    """I dati degli articoli da vedere e le colonne in più viste nei listini (come impostazioni.dart)."""

    def _lista(self, k):
        try:
            v = json.loads(self.s.value(k, "") or "[]")
            return [str(x) for x in v] if isinstance(v, list) else []
        except (ValueError, TypeError):
            return []

    @property
    def campi_listino(self):
        """I dati degli articoli da vedere, nell'ordine scelto (chiavi di campi_listino.py); vuota = come sempre."""
        return self._lista("campi_listino")

    def salva_campi_listino(self, chiavi):
        self.s.setValue("campi_listino", json.dumps(list(chiavi)))
        self._toccato_listino()

    def _toccato_listino(self):
        self.s.setValue("agg_listino", int(time.time() * 1000))

    @property
    def agg_listino(self):
        """Ultima modifica della scelta o delle colonne (va sugli altri dispositivi). Chi le aveva già prima della
        sincronizzazione parte da 1: vale più di un dispositivo nuovo, meno di qualunque modifica vera."""
        try:
            v = self.s.value("agg_listino")
            if v is not None:
                return int(v)
        except (TypeError, ValueError):
            pass
        return 1 if self.campi_listino or self.colonne_listino else 0

    def salva_listino_da_altri(self, campi, colonne, agg):
        self.s.setValue("campi_listino", json.dumps(list(campi)))
        self.s.setValue("colonne_listino", json.dumps(list(colonne)))
        self.s.setValue("agg_listino", agg)

    @property
    def colonne_listino(self):
        """Le colonne in più trovate nei listini caricati (Marca, Modello…), fra cui scegliere."""
        return self._lista("colonne_listino")

    def aggiungi_colonne_listino(self, colonne):
        """Aggiunge le colonne di un listino appena caricato; restituisce quelle mai viste prima."""
        l, nuove = self.colonne_listino, []
        for c in colonne:
            k = c.lower().strip()
            if not c.strip() or any(x.lower().strip() == k for x in l):
                continue
            l.append(c)
            nuove.append(c)
        if nuove:
            self.s.setValue("colonne_listino", json.dumps(l))
            self._toccato_listino()
        return nuove

    def togli_colonna_listino(self, colonna):
        """Toglie dall'elenco una colonna che non serve più (e dalla scelta)."""
        self.s.setValue("colonne_listino", json.dumps([c for c in self.colonne_listino if c != colonna]))
        self.salva_campi_listino([k for k in self.campi_listino if k != f"col:{colonna}"])


class Impostazioni(_CampiListino):
    def __init__(self, settings):
        self.s = settings
        it = settings.value("intestazione")
        self.intestazione = Intestazione.da_json(it) if isinstance(it, dict) else Intestazione()
        try:
            perc = float(settings.value("commissione_percentuale", 0) or 0)
        except (TypeError, ValueError):
            perc = 0.0
        self.commissione = ConfigCommissione(perc, settings.value("commissione_base", BASE_IMPONIBILE) or BASE_IMPONIBILE)
        self._file = {}
        for d in DOMINI:
            j = settings.value(CHIAVI[d])
            self._file[d] = ConfigFile.da_json(j) if isinstance(j, dict) else ConfigFile(abilitato=d == LISTINO)
        # scritte prima della sincronizzazione con Google: valgono più di quelle vuote di un dispositivo nuovo
        if settings.value("agg_intestazione") is None and any(str(v).strip() for v in self.intestazione.per_json().values()):
            settings.setValue("agg_intestazione", 1)
        if settings.value("agg_commissione") is None and self.commissione.percentuale_default > 0:
            settings.setValue("agg_commissione", 1)

    def value(self, k, predefinito=None):
        return self.s.value(k, predefinito)

    def setValue(self, k, v):
        self.s.setValue(k, v)

    def file(self, d):
        return self._file[d]

    def salva_file(self, d, c):
        self._file[d] = c
        self.s.setValue(CHIAVI[d], c.per_json())

    def scollega(self, d):
        self.salva_file(d, ConfigFile(abilitato=d == LISTINO))

    def salva_intestazione(self, i, agg=None):
        """[agg] = momento della modifica (dalla sincronizzazione); di serie adesso."""
        self.intestazione = i
        self.s.setValue("intestazione", i.per_json())
        self.s.setValue("agg_intestazione", agg if agg is not None else int(time.time() * 1000))

    def salva_commissione(self, c, agg=None):
        self.commissione = c
        self.s.setValue("commissione_percentuale", c.percentuale_default)
        self.s.setValue("commissione_base", c.base_calcolo)
        self.s.setValue("agg_commissione", agg if agg is not None else int(time.time() * 1000))

    def _intero(self, k):
        try:
            return int(self.s.value(k, 0) or 0)
        except (TypeError, ValueError):
            return 0

    @property
    def agg_intestazione(self):
        """Ultima modifica (0 = mai cambiata qui: vince quella degli altri dispositivi)."""
        return self._intero("agg_intestazione")

    @property
    def agg_commissione(self):
        return self._intero("agg_commissione")

    # ── Google Drive ──
    @property
    def dispositivo(self):
        """Nome casuale di questo computer, per il suo file su Drive (come sul telefono)."""
        d = self.s.value("dispositivo", "") or ""
        if not d:
            d = secrets.token_hex(8)
            self.s.setValue("dispositivo", d)
        return d

    @property
    def drive(self):
        v = self.s.value("drive", False)
        return v is True or str(v).lower() == "true"

    @property
    def drive_account(self):
        return self.s.value("drive_account", "") or ""

    def imposta_drive(self, si, account=""):
        self.s.setValue("drive", bool(si))
        self.s.setValue("drive_account", account if si else "")
        self.salva_drive_letti({}, "")
        if not si:
            for k in ("drive_ultima", "drive_altri", "drive_ultimo_altri"):
                self.s.setValue(k, 0)
            for k in ("drive_cartella", "drive_cartella_nome"):  # resta scelta nello spazio Google per gli altri
                self.s.setValue(k, "")

    @property
    def drive_letti(self):
        """File degli altri dispositivi già uniti (nome → data di modifica)."""
        try:
            return {str(k): int(v) for k, v in json.loads(self.s.value("drive_letti", "{}") or "{}").items()}
        except (TypeError, ValueError):
            return {}

    @property
    def drive_impronta(self):
        return self.s.value("drive_impronta", "") or ""

    def salva_drive_letti(self, letti, impronta):
        self.s.setValue("drive_letti", json.dumps(letti))
        self.s.setValue("drive_impronta", impronta)

    @property
    def cifre_nascoste(self):
        """Le cifre della home nascoste (come in un'app della banca)."""
        return bool(self.s.value("cifre_nascoste", True))

    def nascondi_cifre(self, si):
        self.s.setValue("cifre_nascoste", bool(si))


def copia_config(c):
    return ConfigFile.da_json(json.loads(json.dumps(c.per_json())))
