"""Dati degli articoli scelti nelle Impostazioni: gli stessi casi di test/campi_listino_test.dart dell'app per telefono
(colonne in più dei listini, file riscritto, scelta e ordine, database, PDF) più le pagine del programma.
Uso: QT_QPA_PLATFORM=offscreen python tests/test_campi_listino.py"""
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import traceback

os.environ.setdefault("TKCLIENTI_LINGUA", "it")  # le prove confrontano i testi italiani
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tkclienti.archivio import Archivio, apri_database  # noqa: E402
from tkclienti.campi_listino import (CAMPI_PREDEFINITI_LISTINO, campi_scelti, colonne_articolo, dati_articolo,  # noqa: E402
                                     dettagli_pdf_articolo, frase_colonne_nuove, valore_campo_listino)
from tkclienti.impostazioni import Impostazioni  # noqa: E402
from tkclienti.json_android import double_java  # noqa: E402
from tkclienti.listino import hash_articoli, leggi_listino, leggi_xlsx, scrivi_xlsx  # noqa: E402
from tkclienti.modelli import ORIGINE_LISTINO, Articolo, Cliente, Intestazione, Preventivo, RigaPreventivo  # noqa: E402
from tkclienti.sincronia import Sincronia  # noqa: E402
from tkclienti.util import Settings  # noqa: E402

CARTELLA = tempfile.mkdtemp(prefix="tkclienti-campi-")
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


def impostazioni():
    return Impostazioni(Settings(os.path.join(CARTELLA, f"imp-{time.time_ns()}.json")))


@prova
def colonne_in_piu_e_file_riscritto():
    l = leggi_listino("codice;descrizione;Marca;prezzo_listino;Modello;origine;Note vuote\n"
                      "A1;Pompa;Bosch;12;X200;listino;\nB2;Tubo;;3;T1;listino;\n".encode(), "fornitore.csv", {})
    uguale(l.colonne, ["Marca", "Modello", "Note vuote"])
    per = {a.codice: a for a in l.articoli}
    uguale(per["A1"].campi, "Marca: Bosch\nModello: X200")
    uguale(per["B2"].campi, "Modello: T1")  # le celle vuote non si scrivono
    # il file Excel riscritto tiene le colonne, e rileggendolo tornano uguali
    x = leggi_xlsx(scrivi_xlsx(l.articoli), {})
    uguale(x.colonne, ["Marca", "Modello"])
    per = {a.codice: a for a in x.articoli}
    uguale((per["A1"].campi, per["B2"].campi), ("Marca: Bosch\nModello: X200", "Modello: T1"))


@prova
def impronta_uguale_a_prima_senza_colonne():
    a = Articolo(codice="A1", descrizione="Pompa", prezzoListino=12, origine=ORIGINE_LISTINO)
    vecchia = hashlib.sha256(f"A1|Pompa|{double_java(12.0)}|{double_java(0.0)}|||{double_java(0.0)}|listino\n"
                             .encode()).hexdigest()
    uguale(hash_articoli([a]), vecchia)
    a.campi = "Marca: Bosch"
    uguale(hash_articoli([a]) != vecchia, True)


@prova
def stessa_impronta_del_telefono():
    """Lo stesso articolo con le colonne in più dà la stessa impronta di listino.dart (stringa uguale)."""
    a = Articolo(codice="A1", descrizione="Pompa", prezzoListino=12, origine=ORIGINE_LISTINO,
                 campi="Marca: Bosch\nModello: X200")
    s = f"A1|Pompa|{double_java(12.0)}|{double_java(0.0)}|||{double_java(0.0)}|listino|Marca: Bosch\nModello: X200\n"
    uguale(hash_articoli([a]), hashlib.sha256(s.encode()).hexdigest())


@prova
def dati_scelti_ordine_e_pdf():
    a = Articolo(codice="A1", descrizione="Pompa", prezzoListino=12, ean13="800", pagina=4,
                 campi="Marca: Bosch\nModello: X200")
    uguale(campi_scelti([]), CAMPI_PREDEFINITI_LISTINO)
    scelti = ["col:Modello", "codice", "col:Colore", "prezzo_listino", "col:Marca", "pagina", "giacenza"]
    uguale([d[1] for d in dati_articolo(a, scelti)], ["Modello", "Codice", "Prezzo di listino", "Marca", "Pagina"])
    uguale(dettagli_pdf_articolo(a, scelti), "Modello: X200 · Marca: Bosch · Pagina: 4")
    uguale(dettagli_pdf_articolo(a, CAMPI_PREDEFINITI_LISTINO), "")
    uguale([c.nome for c in colonne_articolo(a, scelti)], ["Modello", "Marca"])
    uguale(valore_campo_listino(a, "col:  marca "), "Bosch")


@prova
def impostazioni_colonne_scelta_e_colonna_tolta():
    i = impostazioni()
    uguale(i.campi_listino, [])
    uguale(i.aggiungi_colonne_listino(["Marca", "Modello"]), ["Marca", "Modello"])
    uguale(i.aggiungi_colonne_listino(["marca", "Colore"]), ["Colore"])  # «marca» c'è già
    uguale(i.colonne_listino, ["Marca", "Modello", "Colore"])
    uguale("Colonna nuova: Colore" in frase_colonne_nuove(["Colore"]), True)
    uguale(frase_colonne_nuove([]), "")
    i.salva_campi_listino(["col:Modello", "codice"])
    uguale(i.campi_listino, ["col:Modello", "codice"])
    i.togli_colonna_listino("Modello")
    uguale((i.colonne_listino, i.campi_listino), (["Marca", "Colore"], ["codice"]))
    uguale(i.agg_listino > 1, True, "toccata adesso: va sugli altri dispositivi")
    i.salva_listino_da_altri(["prezzo"], ["Marca"], 5)
    uguale((i.campi_listino, i.colonne_listino, i.agg_listino), (["prezzo"], ["Marca"], 5))


@prova
def scelta_fatta_prima_della_sincronizzazione():
    i = impostazioni()
    uguale(i.agg_listino, 0)
    i.s.setValue("campi_listino", '["codice"]')
    uguale(i.agg_listino, 1, "vale poco, ma c'è")


@prova
def caricamento_registra_le_colonne_nuove():
    a = Archivio(apri_database(os.path.join(CARTELLA, f"db-{time.time_ns()}.db")))
    a.ricarica()
    imp = impostazioni()
    s = Sincronia(a, imp)
    e = s._importa_listino(b"codice;descrizione;Marca\nA1;Pompa;Bosch\n", "l.csv", ORIGINE_LISTINO)
    uguale("Colonna nuova: Marca" in e.messaggio, True, e.messaggio)
    uguale(imp.colonne_listino, ["Marca"])
    uguale(a.articoli_per_codice()["A1"].campi, "Marca: Bosch")
    e = s._importa_listino(b"codice;descrizione;Marca\nA1;Pompa;Bosch\n", "l.csv", ORIGINE_LISTINO)
    uguale("Colonn" in e.messaggio, False, e.messaggio)  # la seconda volta niente avviso


@prova
def database_della_versione_6():
    p = os.path.join(CARTELLA, f"v6-{time.time_ns()}.db")
    db = apri_database(p)
    r = Articolo(codice="A1", descrizione="Pompa").per_db(con_id=False)
    r.pop("campi")
    db.execute(f"INSERT INTO articoli ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    db.execute("ALTER TABLE articoli DROP COLUMN campi")
    db.execute("PRAGMA user_version = 6")
    db.close()
    a = Archivio(apri_database(p))
    a.ricarica()
    art = a.articoli_per_codice()["A1"]
    uguale(art.campi, "")
    art.campi = "Marca: Bosch"
    a.scrivi_listino([art])
    uguale(a.articoli_per_codice()["A1"].campi, "Marca: Bosch")
    uguale(sqlite3.connect(p).execute("PRAGMA user_version").fetchone()[0], 7)


@prova
def file_drive_senza_campi_vuoti():
    """Nel file di Google Drive «campi» c'è solo se l'articolo ha colonne in più (come sincro_drive.dart)."""
    from tkclienti.sincro import SincroClienti
    a = Archivio(apri_database(os.path.join(CARTELLA, f"db-{time.time_ns()}.db")))
    a.ricarica()
    a.scrivi_listino([Articolo(codice="A1", descrizione="Pompa", origine=ORIGINE_LISTINO),
                      Articolo(codice="B2", descrizione="Tubo", origine=ORIGINE_LISTINO, campi="Marca: Bosch")])
    sc = SincroClienti.__new__(SincroClienti)
    sc.a, sc.mem = a, impostazioni()
    art = {r["codice"]: r for r in sc.stato()["articoli"]}
    uguale(("campi" in art["A1"], art["B2"].get("campi")), (False, "Marca: Bosch"))


@prova
def pdf_con_i_dati_dell_articolo():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from tkclienti.pdf import crea_pdf
    righe = [RigaPreventivo(codice=f"C{i}", descrizione=f"Pompa idraulica {i}", quantita=1, prezzoUnitario=10)
             for i in range(30)]
    dettagli = [f"Marca: Bosch · Modello: X200 · Colore: rosso fuoco {i}" if i % 2 == 0 else "" for i in range(30)]
    out = os.path.join(CARTELLA, "dati.pdf")
    crea_pdf(Preventivo(numero="2026-008", validita=30, ivaPercentuale=22, totale=100),
             Cliente(nome="Mario", cognome="Rossi"), righe, Intestazione(), out, dettagli)
    with open(out, "rb") as f:
        uguale(f.read(5), b"%PDF-")
    if os.environ.get("ANTEPRIMA_PDF"):
        shutil.copy(out, os.environ["ANTEPRIMA_PDF"])


if __name__ == "__main__":
    shutil.rmtree(CARTELLA, ignore_errors=True)
    print(f"\n{len(FATTI)} prove riuscite, {len(ERRORI)} fallite")
    sys.exit(1 if ERRORI else 0)
