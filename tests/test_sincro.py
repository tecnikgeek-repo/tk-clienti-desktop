"""Prove del motore di sincronizzazione con Google Drive su uno spazio finto: gli stessi casi di
test/sincro_drive_test.dart dell'app per telefono, più il campione scritto dal telefono (tests/campioni) che il
computer deve leggere uguale, e il campione del computer che legge il telefono.
Uso: python tests/test_sincro.py [--campione percorso] (senza rete, senza finestre)."""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta, timezone

os.environ.setdefault("TKCLIENTI_LINGUA", "it")  # le prove confrontano i testi italiani
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tkclienti.archivio import Archivio, apri_database, assegna_uid  # noqa: E402
from tkclienti.modelli import (BASE_TOTALE, Articolo, Cliente, ConfigCommissione, Intestazione, Preventivo,  # noqa: E402
                               RigaPreventivo)
from tkclienti.sincro import FileNuvola, Frase, SincroClienti  # noqa: E402

CARTELLA = tempfile.mkdtemp(prefix="tkclienti-sync-")
CAMPIONI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "campioni")
FATTI, ERRORI = [], []


def uguale(a, b, cosa=""):
    if a != b:
        raise AssertionError(f"{cosa}: atteso {b!r}, trovato {a!r}")


def prova(f):
    try:
        f()
        FATTI.append(f.__name__)
        print(f"OK   {f.__name__}")
    except Exception:  # noqa: BLE001
        ERRORI.append(f.__name__)
        print(f"ERRORE {f.__name__}\n{traceback.format_exc()}")
    return f


class NuvolaFinta:
    def __init__(self):
        self.file = {}
        self.orologio = datetime(2026, 12, 5, tzinfo=timezone.utc)
        self.caricati = 0

    def elenco(self):
        return [FileNuvola(k, k, v[1]) for k, v in self.file.items()]

    def leggi_testo(self, f):
        return self.file[f.nome][0]

    def carica(self, nome, percorso, esistente=None):
        self.caricati += 1
        self.orologio += timedelta(seconds=1)
        with open(percorso, encoding="utf-8") as fh:
            self.file[nome] = (fh.read(), self.orologio)

    def elimina(self, f):
        self.file.pop(f.nome, None)


class MemoriaFinta:
    def __init__(self):
        self.intestazione = Intestazione()
        self.commissione = ConfigCommissione()
        self.agg_intestazione = self.agg_commissione = 0
        self.drive_letti, self.drive_impronta = {}, ""
        self.campi_listino, self.colonne_listino, self.agg_listino = [], [], 0

    def salva_listino_da_altri(self, campi, colonne, agg):
        self.campi_listino, self.colonne_listino, self.agg_listino = campi, colonne, agg

    def salva_intestazione(self, i, agg=None):
        self.intestazione, self.agg_intestazione = i, agg if agg is not None else int(time.time() * 1000)

    def salva_commissione(self, c, agg=None):
        self.commissione, self.agg_commissione = c, agg if agg is not None else int(time.time() * 1000)

    def salva_drive_letti(self, letti, impronta):
        self.drive_letti, self.drive_impronta = letti, impronta


class Dispositivo:
    def __init__(self, nuvola, nome):
        self.a = Archivio(apri_database(os.path.join(CARTELLA, f"{nome}-{time.time_ns()}.db")))
        self.a.ricarica()
        self.m = MemoriaFinta()
        self.s = SincroClienti(self.a, self.m, nuvola, nome, CARTELLA)

    def sync(self):
        self.s.esegui()

    def dati(self):
        x = self.s.stato()
        return json.dumps({k: x[k] for k in ("clienti", "articoli", "preventivi", "movimenti", "intestazione")},
                          sort_keys=True)


def pausa():
    time.sleep(0.003)


def nuovo_preventivo(a, cliente_id, codice="A1"):
    art = a.articolo_per_codice(codice)
    return a.salva_preventivo(Preventivo(clienteId=cliente_id), [
        RigaPreventivo(codice=codice, descrizione="Filtro", quantita=2, prezzoUnitario=10,
                       articoloId=art.id if art else None)])


def coppia():
    n = NuvolaFinta()
    return n, Dispositivo(n, "aaaa"), Dispositivo(n, "bbbb")


@prova
def tutto_arriva_con_i_collegamenti_giusti():
    _, a, b = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Mario", cognome="Rossi", telefono="333 1234567"))
    a.a.salva_articolo(Articolo(codice="A1", descrizione="Filtro olio", prezzoListino=12.5, giacenza=5))
    a.a.movimenta_giacenza(a.a.articolo_per_codice("A1"), -2, "SCARICO", "Vendita")
    nuovo_preventivo(a.a, id_c)
    a.m.salva_intestazione(Intestazione(ragioneSociale="Officina Esposito"))
    a.sync()
    b.sync()
    uguale(b.a.clienti[0].nominativo, "Mario Rossi")
    p = b.a.preventivi[0]
    uguale(b.a.cliente(p.clienteId).nominativo, "Mario Rossi")
    _, righe = b.a.preventivo_con_righe(p.id)
    art = b.a.articolo_per_codice("A1")
    uguale(righe[0].articoloId, art.id, "riga collegata all'articolo")
    uguale(art.giacenza, 3.0)
    uguale(b.a.movimenti(art.id)[0].quantita, -2.0)
    uguale(b.m.intestazione.ragioneSociale, "Officina Esposito")
    uguale(b.dati(), a.dati())


@prova
def modifiche_incrociate_vale_l_ultima():
    _, a, b = coppia()
    id_a = a.a.salva_cliente(Cliente(nome="Anna"))
    id_b = a.a.salva_cliente(Cliente(nome="Bruno"))
    a.sync()
    b.sync()
    pausa()
    x = a.a.cliente(id_a).copia()
    x.telefono = "111"
    a.a.salva_cliente(x)
    bruno = next(c for c in b.a.clienti if c.nome == "Bruno").copia()
    bruno.telefono = "222"
    b.a.salva_cliente(bruno)
    pausa()
    anna = next(c for c in b.a.clienti if c.nome == "Anna").copia()
    anna.email = "anna@b.it"
    b.a.salva_cliente(anna)
    for d in (a, b, a):
        d.sync()
    uguale(b.dati(), a.dati())
    uguale(a.a.cliente(id_a).email, "anna@b.it")
    uguale(a.a.cliente(id_a).telefono, "")
    uguale(a.a.cliente(id_b).telefono, "222")


@prova
def cancellazioni_arrivano_e_non_ricompaiono():
    _, a, b = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Carla"))
    a.a.salva_articolo(Articolo(codice="A1", descrizione="Filtro"))
    id_p = nuovo_preventivo(a.a, id_c)
    a.sync()
    b.sync()
    uguale(len(b.a.preventivi), 1)
    pausa()
    a.a.elimina_preventivo(next(p for p in a.a.preventivi if p.id == id_p))
    a.a.elimina_articolo(a.a.articolo_per_codice("A1"))
    a.a.elimina_cliente(a.a.cliente(id_c))
    for d in (a, b, a, b):
        d.sync()
    uguale(b.a.preventivi, [])
    uguale(b.a.clienti, [])
    uguale(b.a.n_articoli, 0)
    uguale(a.a.clienti, [])
    uguale(b.dati(), a.dati())


@prova
def cliente_cancellato_ma_con_preventivo_nuovo_resta():
    _, a, b = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Dario"))
    a.sync()
    b.sync()
    pausa()
    a.a.elimina_cliente(a.a.cliente(id_c))
    pausa()
    nuovo_preventivo(b.a, b.a.clienti[0].id)
    for d in (a, b, a, b):
        d.sync()
    uguale(a.a.clienti[0].nome, "Dario")
    uguale(len(a.a.preventivi), 1)
    uguale(b.dati(), a.dati())


@prova
def stesso_numero_su_due_dispositivi():
    _, a, b = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Elena"))
    a.sync()
    b.sync()
    nuovo_preventivo(a.a, id_c)
    nuovo_preventivo(b.a, b.a.clienti[0].id)
    uguale(a.a.preventivi[0].numero, b.a.preventivi[0].numero)
    for d in (a, b, a, b):
        d.sync()
    numeri = {p.numero for p in a.a.preventivi}
    uguale(len(numeri), 2)
    uguale({p.numero for p in b.a.preventivi}, numeri)
    uguale(b.dati(), a.dati())


@prova
def codice_articolo_cambiato():
    _, a, b = coppia()
    a.a.salva_articolo(Articolo(codice="VECCHIO", descrizione="Pastiglie"))
    a.sync()
    b.sync()
    pausa()
    x = a.a.articolo_per_codice("VECCHIO").copia()
    x.codice = "NUOVO"
    a.a.salva_articolo(x)
    a.sync()
    b.sync()
    uguale(b.a.articolo_per_codice("VECCHIO"), None)
    uguale(b.a.articolo_per_codice("NUOVO").descrizione, "Pastiglie")


@prova
def tre_dispositivi():
    n, a, b = coppia()
    c = Dispositivo(n, "cccc")
    a.a.salva_cliente(Cliente(nome="Franco"))
    b.a.salva_cliente(Cliente(nome="Gina"))
    c.a.salva_articolo(Articolo(codice="Z9", descrizione="Olio"))
    c.m.salva_commissione(ConfigCommissione(7))
    for d in (a, b, c, a, b, c):
        d.sync()
    uguale({x.nome for x in a.a.clienti}, {"Franco", "Gina"})
    uguale(a.dati(), b.dati())
    uguale(b.dati(), c.dati())
    uguale(a.m.commissione.percentuale_default, 7.0)


@prova
def senza_modifiche_non_si_rimanda():
    n, a, _ = coppia()
    a.a.salva_cliente(Cliente(nome="Ugo"))
    a.sync()
    prima = n.caricati
    a.sync()
    a.sync()
    uguale(n.caricati, prima)


@prova
def versione_futura():
    n, a, _ = coppia()
    n.file["clienti-dati-futuro.json"] = (json.dumps({"app": "tk-clienti", "formato": 2}),
                                          datetime(2027, 1, 1, tzinfo=timezone.utc))
    a.a.salva_cliente(Cliente(nome="Vera"))
    try:
        a.sync()
        raise AssertionError("doveva chiedere di aggiornare")
    except Frase as e:
        uguale("Aggiorna tk-clienti" in str(e), True)
    uguale("clienti-dati-aaaa.json" in n.file, False)


@prova
def svuota_solo_i_file_di_tk_clienti():
    n, a, _ = coppia()
    n.file["dati-telefono.json"] = ("{}", datetime(2026, 1, 1, tzinfo=timezone.utc))
    n.file["doc-abc"] = ("x", datetime(2026, 1, 1, tzinfo=timezone.utc))
    a.a.salva_cliente(Cliente(nome="Zeno"))
    a.sync()
    a.s.svuota()
    uguale(set(n.file), {"dati-telefono.json", "doc-abc"})


@prova
def scelta_dei_dati_degli_articoli():
    _, a, b = coppia()
    a.sync()
    uguale("listino" in a.s.stato(), False, "mai toccata: il file resta quello di prima")
    a.m.campi_listino, a.m.colonne_listino, a.m.agg_listino = ["codice", "col:Marca", "prezzo"], ["Marca", "Modello"], 100
    a.sync()
    b.sync()
    uguale(b.m.campi_listino, ["codice", "col:Marca", "prezzo"])
    uguale(b.m.colonne_listino, ["Marca", "Modello"])
    b.m.campi_listino, b.m.agg_listino = ["col:Modello", "codice"], 200
    for d in (b, a, b):
        d.sync()
    uguale(a.m.campi_listino, ["col:Modello", "codice"], "vale l'ultima")
    uguale(b.m.campi_listino, ["col:Modello", "codice"], "una scelta più vecchia non torna indietro")
    uguale(a.m.agg_listino, 200)


@prova
def uid_dopo_l_aggiornamento():
    _, a, _ = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Ivo"))
    a.a.db.execute("UPDATE clienti SET uid = '' WHERE id = ?", (id_c,))
    assegna_uid(a.a.db)
    uguale(len(a.a._query("SELECT uid FROM clienti")[0]["uid"]), 32)


@prova
def legge_il_file_scritto_dal_telefono():
    """Campione prodotto dall'app (test/sincro_drive_test.dart con CAMPIONE=...)."""
    with open(os.path.join(CAMPIONI, "drive-dal-telefono.json"), encoding="utf-8") as fh:
        testo = fh.read()
    n, pc, _ = coppia()
    n.file["clienti-dati-telefono.json"] = (testo, datetime(2026, 12, 5, tzinfo=timezone.utc))
    pc.sync()
    uguale(pc.a.clienti[0].nominativo, "Mario Rossi")
    uguale(pc.a.clienti[0].citta, "Napoli")
    uguale(pc.a.clienti[0].campi, "Targa: AB123CD\nKm: 125.000", "gli altri dati del cliente arrivano")
    art = pc.a.articolo_per_codice("A1")
    uguale(art.descrizione, "Filtro olio «Bosch»")
    uguale(art.giacenza, 3.0)
    uguale(len(pc.a.movimenti(art.id)), 1)
    p = pc.a.preventivi[0]
    _, righe = pc.a.preventivo_con_righe(p.id)
    uguale(righe[0].articoloId, art.id)
    uguale(pc.m.intestazione.ragioneSociale, "Officina Esposito")
    uguale(pc.m.commissione.base_calcolo, BASE_TOTALE)
    uguale(len(pc.a.eliminati), 1, "la cancellazione del telefono resta ricordata")
    uguale(pc.m.campi_listino, ["codice", "col:Marca", "descrizione"], "la scelta dei dati arriva")
    uguale(pc.m.colonne_listino, ["Marca"])
    # rimesso in uscita dal computer, il contenuto è lo stesso del telefono
    tel = json.loads(testo)
    mio = pc.s.stato()
    for k in ("clienti", "articoli", "preventivi", "movimenti", "eliminati"):
        uguale(json.dumps(mio[k], sort_keys=True), json.dumps(tel[k], sort_keys=True), k)


def campione(dove):
    """Scrive il file di un computer: l'app per telefono lo deve leggere uguale (test Dart)."""
    n, a, _ = coppia()
    id_c = a.a.salva_cliente(Cliente(nome="Luca", cognome="Bianchi", telefono="333 7654321", citta="Salerno",
                                     campi="Targa: CD456EF\nKm: 80.000"))
    a.a.salva_articolo(Articolo(codice="B7", descrizione="Pastiglie «Brembo»", prezzoListino=40, giacenza=4))
    a.a.movimenta_giacenza(a.a.articolo_per_codice("B7"), -1, "SCARICO", "Vendita")
    nuovo_preventivo(a.a, id_c, codice="B7")
    a.m.salva_intestazione(Intestazione(ragioneSociale="Ricambi Bianchi"))
    a.m.salva_listino_da_altri(["col:Modello", "prezzo"], ["Modello"], 7)
    a.sync()
    with open(dove, "w", encoding="utf-8") as fh:
        fh.write(n.file["clienti-dati-aaaa.json"][0])


if __name__ == "__main__":
    if "--campione" in sys.argv:
        campione(sys.argv[sys.argv.index("--campione") + 1])
    shutil.rmtree(CARTELLA, ignore_errors=True)
    print(f"\n{len(FATTI)} prove riuscite, {len(ERRORI)} fallite")
    sys.exit(1 if ERRORI else 0)
