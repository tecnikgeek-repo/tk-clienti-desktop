"""Impostazioni di tk-clienti (impostazioni.dart): intestazione del PDF, commissione agente e i tre file collegati
(listino, clienti, preventivi). Sul computer un file collegato è un percorso nella cartella di Dropbox, Google Drive
o OneDrive: il programma del cloud lo porta sugli altri dispositivi, tk-clienti lo legge e lo scrive."""
import json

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


class Impostazioni:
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

    def salva_intestazione(self, i):
        self.intestazione = i
        self.s.setValue("intestazione", i.per_json())

    def salva_commissione(self, c):
        self.commissione = c
        self.s.setValue("commissione_percentuale", c.percentuale_default)
        self.s.setValue("commissione_base", c.base_calcolo)

    @property
    def cifre_nascoste(self):
        """Le cifre della home nascoste (come in un'app della banca)."""
        return bool(self.s.value("cifre_nascoste", True))

    def nascondi_cifre(self, si):
        self.s.setValue("cifre_nascoste", bool(si))


def copia_config(c):
    return ConfigFile.da_json(json.loads(json.dumps(c.per_json())))
