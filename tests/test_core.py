"""Test del motore di tk-clienti per computer: gli stessi casi di test/dati_test.dart dell'app per telefono (JSON
byte per byte, file clienti/preventivi, database, listino) più la sincronizzazione con i file collegati.
Uso: python tests/test_core.py (senza rete, senza finestre)."""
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

from tkclienti.archivio import CLIENTI, LISTINO, PREVENTIVI, Archivio, Avviso, apri_database  # noqa: E402
from tkclienti.backup import leggi_file_clienti, leggi_file_preventivi, serializza_clienti, serializza_preventivi  # noqa: E402
from tkclienti.formati import data, euro, leggi_numero, numero, per_campo, percentuale  # noqa: E402
from tkclienti.impostazioni import Impostazioni  # noqa: E402
from tkclienti.json_android import double_java, json_android, numero_json  # noqa: E402
from tkclienti.listino import hash_articoli, leggi_listino, leggi_xlsx, scrivi_xlsx  # noqa: E402
from tkclienti.modelli import (ORIGINE_LISTINO, Articolo, Cliente, ConfigCommissione, Intestazione, Preventivo,  # noqa: E402
                               RigaPreventivo, calcola_totali, commissione_preventivo, BASE_TOTALE)
from tkclienti.sincronia import Sincronia  # noqa: E402
from tkclienti.util import Settings  # noqa: E402

CARTELLA = tempfile.mkdtemp(prefix="tkclienti-test-")
FATTI, ERRORI = [], []


def uguale(a, b, cosa=""):
    if a != b:
        raise AssertionError(f"{cosa}: atteso {b!r}, trovato {a!r}")


def vero(c, cosa=""):
    if not c:
        raise AssertionError(cosa or "condizione falsa")


def errore_atteso(f, tipo=Avviso):
    try:
        f()
    except tipo:
        return
    raise AssertionError(f"doveva dare {tipo.__name__}")


def prova(f):
    try:
        f()
        FATTI.append(f.__name__)
        print(f"OK   {f.__name__}")
    except Exception:  # noqa: BLE001
        ERRORI.append(f.__name__)
        print(f"ERRORE {f.__name__}\n{traceback.format_exc()}")
    return f


def nuovo():
    p = os.path.join(CARTELLA, f"db-{time.time_ns()}.db")
    a = Archivio(apri_database(p))
    a.ricarica()
    return a


def mario():
    return Cliente(nome="Mario", cognome="Rossi", telefono="333 1234567", email="mario@esempio.it",
                   indirizzo="Via Roma 1", cap="80100", citta="Napoli", provincia="NA")


@prova
def json_come_android():
    uguale(numero_json(22.0), "22")
    uguale(numero_json(-1.0), "-1")
    uguale(numero_json(12.5), "12.5")
    uguale(numero_json(0.1 + 0.2), "0.30000000000000004")
    uguale(numero_json(12345678.5), "1.23456785E7")
    uguale(numero_json(0.0001), "1.0E-4")
    uguale(numero_json(1700000000000), "1700000000000")
    uguale(double_java(10.0), "10.0")
    uguale(double_java(1e7), "1.0E7")
    uguale(double_java(0.001), "0.001")
    uguale(double_java(1.5e-7), "1.5E-7")
    uguale(double_java(123456789012.0), "1.23456789012E11")
    s = json_android({"a": 1, "b": 'x/y "z"\n', "c": None, "d": [], "e": [{"f": 2.0}], "g": {}})
    uguale(s, '{\n  "a": 1,\n  "b": "x\\/y \\"z\\"\\n",\n  "c": null,\n  "d": [],\n  "e": [\n    {\n      "f": 2\n'
              '    }\n  ],\n  "g": {}\n}', "jsonAndroid")
    uguale(json_android({"u": "à€\u0001"}), '{\n  "u": "à€\\u0001"\n}')


@prova
def formati_come_telefono():
    uguale(numero(1234.565), "1.234,57")
    uguale(numero(-0.004), "0,00")
    uguale(euro(12), "12,00\u00a0€")
    uguale(percentuale(5.25), "5,25")
    uguale(percentuale(5.0), "5")
    uguale(leggi_numero("1.234,56 €"), 1234.56)
    uguale(leggi_numero("1.500"), 1500.0)
    uguale(leggi_numero("12.5"), 12.5)
    uguale(per_campo(12.0), "12")
    uguale(per_campo(12.5), "12,5")


@prova
def file_dei_clienti():
    it = Intestazione(ragioneSociale="TecnikGeek", iban="IT00X", sito="https://pietrodefilippis.it")
    c = mario()
    c.id, c.commissionePerc = 7, 5.5
    cont = serializza_clienti([c], it)
    testo = cont.byte.decode("utf-8")
    vero(testo.startswith('{\n  "version": 1,\n  "tipo": "clienti",\n  "intestazione": {\n    "ragioneSociale": '
                          '"TecnikGeek",'), "inizio del file")
    vero('"sito": "https:\\/\\/pietrodefilippis.it"' in testo, "barre come Android")
    vero('      "id": 7,\n      "nome": "Mario",' in testo, "rientri")
    vero('"commissionePerc": 5.5,' in testo, "commissione")
    clienti, intest = leggi_file_clienti(cont.byte)
    uguale(clienti[0].nominativo, "Mario Rossi")
    uguale(clienti[0].commissionePerc, 5.5)
    uguale(intest.iban, "IT00X")
    uguale(serializza_clienti(clienti, intest).hash, cont.hash, "stessa impronta dopo il ritorno")
    errore_atteso(lambda: leggi_file_preventivi(cont.byte))


@prova
def file_scritto_dal_telefono_riscritto_identico():
    """Un clienti.json com'è scritto dall'app (Room/Kotlin e Flutter): letto e riscritto deve dare gli stessi byte."""
    telefono = ('{\n  "version": 1,\n  "tipo": "clienti",\n  "intestazione": {\n    "ragioneSociale": "Ditta \\/ Srl",\n'
                '    "indirizzo": "",\n    "cap": "",\n    "citta": "",\n    "provincia": "",\n    "piva": "",\n'
                '    "codiceFiscale": "",\n    "telefono": "",\n    "email": "",\n    "pec": "",\n    "sito": "",\n'
                '    "iban": "",\n    "noteFooter": "Grazie\\n"\n  },\n  "clienti": [\n    {\n      "id": 1,\n'
                '      "nome": "Anna",\n      "cognome": "Verdi",\n      "telefono": "",\n      "email": "",\n'
                '      "piva": "",\n      "codiceFiscale": "",\n      "codiceSdi": "",\n      "pec": "",\n'
                '      "indirizzo": "",\n      "cap": "",\n      "citta": "",\n      "provincia": "",\n'
                '      "note": "",\n      "tag": "",\n      "commissionePerc": -1,\n      "createdAt": 1733300000000,\n'
                '      "updatedAt": 1733300000000\n    }\n  ]\n}').encode("utf-8")
    clienti, it = leggi_file_clienti(telefono)
    uguale(serializza_clienti(clienti, it).byte, telefono, "byte identici")


@prova
def database_clienti_preventivi_blocchi():
    a = nuovo()
    id_c = a.salva_cliente(mario())
    uguale(len(a.clienti), 1)
    righe = [RigaPreventivo(descrizione="A", quantita=2, prezzoUnitario=100, scontoPercentuale=10),
             RigaPreventivo(descrizione="B", quantita=1, prezzoUnitario=50)]
    imp, iva, tot = calcola_totali(righe, 22, 0)
    uguale(imp, 230.0)
    vero(abs(iva - 50.6) < 1e-9 and abs(tot - 280.6) < 1e-9, "totali")
    anno = time.localtime().tm_year
    p1 = a.salva_preventivo(Preventivo(clienteId=id_c, totaleImponibile=imp, totaleIva=iva, totale=tot), righe)
    p, rr = a.preventivo_con_righe(p1)
    uguale(p.numero, f"{anno}-001")
    uguale([r.ordine for r in rr], [0, 1])
    p2 = a.salva_preventivo(Preventivo(clienteId=id_c), righe[:1])
    uguale(a.preventivo_con_righe(p2)[0].numero, f"{anno}-002")
    a.elimina_preventivo(a.preventivo_con_righe(p1)[0])
    p3 = a.salva_preventivo(Preventivo(clienteId=id_c), righe[:1])
    uguale(a.preventivo_con_righe(p3)[0].numero, f"{anno}-003", "mai il conteggio")
    uguale(a.elimina_cliente(a.cliente(id_c)), False, "cliente con preventivi")
    # il database stesso impedisce di cancellare un cliente con preventivi
    errore_atteso(lambda: a.db.execute("DELETE FROM clienti WHERE id = ?", (id_c,)), sqlite3.IntegrityError)
    cfg = ConfigCommissione(5, BASE_TOTALE)
    uguale(round(commissione_preventivo(Preventivo(totale=200, totaleImponibile=100), -1, cfg), 6), 10.0)
    uguale(round(commissione_preventivo(Preventivo(totale=200, totaleImponibile=100), 10, cfg), 6), 20.0)


@prova
def file_dei_preventivi_e_sostituzioni():
    a = nuovo()
    id_c = a.salva_cliente(mario())
    art = Articolo(codice="X1", descrizione="Pezzo", prezzoListino=5)
    a.salva_articolo(art)
    a.salva_preventivo(Preventivo(clienteId=id_c), [RigaPreventivo(descrizione="r", articoloId=art.id)])
    a.movimenta_giacenza(a.articolo(art.id), 3, "CARICO", "prova")
    cont = serializza_preventivi(a.tutti_preventivi(), a.tutte_righe(), a.tutti_movimenti())
    uguale(cont.conteggi, {"preventivi": 1, "righe": 1, "movimenti": 1})
    prev, righe, mov = leggi_file_preventivi(cont.byte)
    uguale(a.sostituisci_preventivi(prev, righe, mov), 0)
    uguale(serializza_preventivi(a.tutti_preventivi(), a.tutte_righe(), a.tutti_movimenti()).byte, cont.byte)
    altro = Preventivo(id=99, numero="X", clienteId=999)
    errore_atteso(lambda: a.sostituisci_preventivi([altro], [], []))
    uguale(len(a.preventivi), 1, "niente toccato")
    tenuti = a.sostituisci_clienti([Cliente(id=50, nome="Nuovo")])
    uguale(tenuti, 1)
    uguale({c.id for c in a.clienti}, {id_c, 50})


@prova
def migrazione_schema_1():
    p = os.path.join(CARTELLA, "vecchio.db")
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE clienti (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, nome TEXT NOT NULL, "
               "cognome TEXT NOT NULL, telefono TEXT NOT NULL, email TEXT NOT NULL, piva TEXT NOT NULL, "
               "codiceFiscale TEXT NOT NULL, codiceSdi TEXT NOT NULL, pec TEXT NOT NULL, indirizzo TEXT NOT NULL, "
               "cap TEXT NOT NULL, citta TEXT NOT NULL, provincia TEXT NOT NULL, note TEXT NOT NULL, tag TEXT NOT NULL, "
               "createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL)")
    db.execute("CREATE TABLE articoli (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, codice TEXT NOT NULL, "
               "descrizione TEXT NOT NULL, prezzoListino REAL NOT NULL, prezzoRivenditore REAL NOT NULL, pagina INTEGER, "
               "ean13 TEXT NOT NULL, giacenza REAL NOT NULL, unitaMisura TEXT NOT NULL, categoria TEXT NOT NULL, "
               "note TEXT NOT NULL, createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL)")
    db.execute("CREATE TABLE preventivi (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, numero TEXT NOT NULL, "
               "clienteId INTEGER NOT NULL, data INTEGER NOT NULL, validita INTEGER NOT NULL, ivaPercentuale REAL NOT NULL, "
               "scontoGlobale REAL NOT NULL, totaleImponibile REAL NOT NULL, totaleIva REAL NOT NULL, totale REAL NOT NULL, "
               "note TEXT NOT NULL, stato TEXT NOT NULL, createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL)")
    db.execute("INSERT INTO clienti (nome,cognome,telefono,email,piva,codiceFiscale,codiceSdi,pec,indirizzo,cap,citta,"
               "provincia,note,tag,createdAt,updatedAt) VALUES ('Anna','Verdi','','','','','','','','','','','','',1,1)")
    db.execute("INSERT INTO articoli (codice,descrizione,prezzoListino,prezzoRivenditore,ean13,giacenza,unitaMisura,"
               "categoria,note,createdAt,updatedAt) VALUES ('L1','Dal listino',9.9,0,'',0,'PZ','','',1,1)")
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()
    a = Archivio(apri_database(p))
    a.ricarica()
    uguale(a.clienti[0].commissionePerc, -1.0)
    uguale(a.articolo_per_codice("L1").origine, ORIGINE_LISTINO)


@prova
def listino_csv_excel_impronta():
    a = nuovo()
    a.salva_articolo(Articolo(codice="MAN", descrizione="Aggiunto a mano", prezzoListino=1))
    csv = ("\ufeffcodice;descrizione;prezzo_listino;prezzo_rivenditore;ean13;pagina;giacenza\n"
           'A1;"Valvola; ottone";12,50;10;800123;4;3\n'
           "MAN;Dal file;99;;;;\n"
           ";senza codice;1;;;;\n"
           "B2;Tubo 1/2 pollice;1.250,00;;;;\n").encode("utf-8")
    l = leggi_listino(csv, "listino.csv", a.articoli_per_codice())
    uguale(l.totali, 4)
    uguale(len(l.errori), 1)
    uguale(l.codici_visti, {"A1", "MAN", "B2"})
    uguale([x.codice for x in l.articoli], ["A1", "B2"], "MAN è manuale: non si tocca")
    a.scrivi_listino(l.articoli)
    a1 = a.articolo_per_codice("A1")
    uguale(a1.descrizione, "Valvola; ottone")
    uguale(a1.prezzoListino, 12.5)
    uguale(a1.prezzoRivenditore, 10.0)
    uguale(a1.pagina, 4)
    uguale(a.articolo_per_codice("B2").prezzoListino, 1250.0)
    uguale(a.articolo_per_codice("MAN").descrizione, "Aggiunto a mano")
    r = leggi_xlsx(scrivi_xlsx(a.tutti_articoli()), {})
    uguale(r.errori, [])
    uguale(r.codici_visti, {"A1", "B2", "MAN"})
    ra1 = next(x for x in r.articoli if x.codice == "A1")
    uguale((ra1.prezzoListino, ra1.pagina, ra1.ean13), (12.5, 4, "800123"))
    uguale(a.togli_listino_assenti({"A1"}), 1)
    uguale(a.n_articoli, 2)
    h = hash_articoli([Articolo(codice="A", descrizione="d", prezzoListino=12.5, prezzoRivenditore=10, giacenza=3)])
    uguale(h, hashlib.sha256("A|d|12.5|10.0|||3.0|manuale\n".encode()).hexdigest())


def due_dispositivi():
    """Due computer (o un computer e un telefono) con gli stessi file collegati in una cartella «cloud»."""
    cloud = tempfile.mkdtemp(prefix="cloud-", dir=CARTELLA)
    out = []
    for nome in ("uno", "due"):
        a = nuovo()
        imp = Impostazioni(Settings(os.path.join(CARTELLA, f"imp-{nome}-{time.time_ns()}.json")))
        s = Sincronia(a, imp)
        a.on_modifica = s.pianifica
        out.append((a, imp, s))
    return cloud, out


@prova
def sincronizzazione_tra_due_dispositivi():
    cloud, ((a1, i1, s1), (a2, i2, s2)) = due_dispositivi()
    fc, fp = os.path.join(cloud, "clienti.json"), os.path.join(cloud, "preventivi.json")
    id_c = a1.salva_cliente(mario())
    a1.salva_preventivo(Preventivo(clienteId=id_c, totale=10), [RigaPreventivo(descrizione="r", prezzoUnitario=10)])
    i1.salva_intestazione(Intestazione(ragioneSociale="TecnikGeek"))
    vero(s1.collega_nuovo(CLIENTI, fc).ok and s1.collega_nuovo(PREVENTIVI, fp).ok, "file creati")
    uguale(s1.da_salvare(tutti=True), [], "salvati, niente in attesa")
    # secondo dispositivo vuoto: collegando i file esistenti li prende da solo
    vero(s2.collega_esistente(CLIENTI, fc).ok)
    vero(s2.collega_esistente(PREVENTIVI, fp).ok)
    uguale(a2.clienti[0].nominativo, "Mario Rossi")
    uguale(len(a2.preventivi), 1)
    uguale(i2.intestazione.ragioneSociale, "TecnikGeek")
    # stessa impronta: il secondo non riscrive il file
    mtime = os.stat(fc).st_mtime_ns
    uguale(s2.salva(CLIENTI).messaggio, "Clienti già aggiornati")
    uguale(os.stat(fc).st_mtime_ns, mtime, "file non riscritto")
    # modifica sul secondo → salvataggio → il primo la scarica quando torna sulla finestra
    c = a2.clienti[0].copia()
    c.telefono = "081 000"
    a2.salva_cliente(c)
    uguale(s2.da_salvare(), [], "aspetta 2 minuti")
    uguale(s2.da_salvare(tutti=True), [CLIENTI])
    s2.salva_in_attesa(tutti=True)
    t = time.time() + 5
    os.utime(fc, (t, t))  # il cloud consegna il file più tardi
    s1.in_primo_piano()
    uguale(a1.clienti[0].telefono, "081 000", "scaricato")
    # modifiche locali non salvate: non si sovrascrivono con il file
    c1 = a1.clienti[0].copia()
    c1.email = "nuova@esempio.it"
    a1.salva_cliente(c1)
    t += 5
    os.utime(fc, (t, t))
    e = s1.scarica_se_piu_nuovo(CLIENTI)
    vero(e is not None and not e.ok, "bloccato per le modifiche locali")
    uguale(a1.clienti[0].email, "nuova@esempio.it")
    # blocco: con zero clienti non si svuota il file
    a3, i3, s3 = nuovo(), None, None
    i3 = Impostazioni(Settings(os.path.join(CARTELLA, f"imp-tre-{time.time_ns()}.json")))
    s3 = Sincronia(a3, i3)
    cfg = i3.file(CLIENTI)
    cfg.percorso, cfg.nome, cfg.abilitato = fc, "clienti.json", True
    i3.salva_file(CLIENTI, cfg)
    vero(not s3.salva(CLIENTI).ok, "bloccato con zero clienti")
    vero(os.path.getsize(fc) > 300, "file intatto")


@prova
def sincronizzazione_listino_excel():
    cloud, ((a1, i1, s1), _) = due_dispositivi()
    fx = os.path.join(cloud, "listino.xlsx")
    with open(fx, "wb") as fh:
        fh.write(scrivi_xlsx([Articolo(codice="L1", descrizione="Uno", prezzoListino=3, origine=ORIGINE_LISTINO),
                              Articolo(codice="L2", descrizione="Due", prezzoListino=4, origine=ORIGINE_LISTINO)]))
    e = s1.collega_listino(fx)
    vero(e.ok, e.messaggio)
    uguale(a1.n_articoli, 2)
    uguale(s1.listino_da_file(forza=False).messaggio, "Listino già aggiornato")
    a1.salva_articolo(Articolo(codice="M1", descrizione="A mano", prezzoListino=9))
    uguale(s1.da_salvare(tutti=True), [LISTINO])
    vero(s1.salva(LISTINO).ok)
    r = leggi_xlsx(open(fx, "rb").read(), {})
    uguale(r.codici_visti, {"L1", "L2", "M1"}, "il manuale è nel file")
    uguale(s1.salva(LISTINO).messaggio, "Listino già aggiornato (3 articoli)")


@prova
def preventivo_pdf_e_dati_sullo_stesso_cliente():
    a = nuovo()
    id_c = a.salva_cliente(mario())
    uguale(a.cerca_clienti("rossi mario")[0].id, id_c)
    uguale(a.cerca_clienti("napoli")[0].id, id_c)
    uguale(a.cerca_clienti("zzz"), [])
    uguale(data(0)[-4:], "1970")


@prova
def coppia_con_tk_note():
    import json
    import sys as _sys
    from tkclienti import coppia, tk_coppia
    uguale(coppia.numero_whatsapp("333 1234567"), "393331234567")
    uguale(coppia.numero_whatsapp("+41 79 123 45 67"), "41791234567")
    uguale(coppia.numero_whatsapp("0039 333 1234567"), "393331234567")
    uguale(coppia.numero_whatsapp("081 5550000"), "390815550000")
    uguale(coppia.numero_whatsapp(""), "")
    # stesso cliente per nome (nei due ordini) o per telefono; i contatti mancanti si completano
    a = nuovo()
    id_m = a.salva_cliente(Cliente(nome="Mario", cognome="Rossi", telefono=""))
    x = coppia.leggi_cliente_coppia(json.dumps({"nome": "rossi  mario", "telefono": "+39 333 1234567"}))
    uguale(coppia.cliente_da_coppia(a, x), id_m)
    a.ricarica()
    uguale(a.cliente(id_m).telefono, "+39 333 1234567")
    y = coppia.leggi_cliente_coppia(json.dumps({"nome": "Studio Neri", "telefono": "3331234567"}))
    uguale(coppia.cliente_da_coppia(a, y), id_m, "stesso telefono")
    z = coppia.leggi_cliente_coppia(json.dumps({"nome": "Laura Bianchi", "email": "l@esempio.it"}))
    id_l = coppia.cliente_da_coppia(a, z)
    a.ricarica()
    uguale(a.cliente(id_l).email, "l@esempio.it")
    uguale(coppia.leggi_cliente_coppia("rotto")["nome"], "")
    # legame con la cartella di tk-note: tiene anche se cambiano nome e telefono
    id_c = coppia.cliente_da_coppia(a, coppia.leggi_cliente_coppia(json.dumps({"uid": "cart9", "nome": "Gino Verdi"})))
    a.ricarica()
    c = a.cliente(id_c)
    uguale(c.rifNote, "cart9", "legame ricordato")
    uguale(json.loads(coppia.cliente_coppia(c))["rif"], "cart9", "il legame viaggia")
    c.nome, c.cognome, c.telefono = "Luigi", "Verdi Impianti", "081 1"
    a.salva_cliente(c)
    uguale(coppia.cliente_da_coppia(a, coppia.leggi_cliente_coppia(json.dumps({"uid": "cart9", "nome": "Gino Verdi"}))),
           id_c, "per legame")
    uguale(coppia.cliente_da_coppia(a, coppia.leggi_cliente_coppia(json.dumps({"rif": c.uid, "nome": "Altro"}))),
           id_c, "per uid")
    # trasporto: la casella, l'allegato copiato, il programma che non c'è
    vecchio = dict(os.environ)
    os.environ["TK_COPPIA"] = os.path.join(CARTELLA, "coppia")
    os.makedirs(os.environ["TK_COPPIA"], exist_ok=True)
    try:
        uguale(tk_coppia.installato("tk-note"), False)
        uguale(tk_coppia.manda("tk-clienti", "tk-note", {"cosa": "cliente"}), False)
        # «tk-note» finto: si registra con un comando che esiste ed è aperto (niente avvio)
        finto = os.path.join(CARTELLA, "finto_run.py")
        open(finto, "w").close()
        tk_coppia.battito("tk-note", "1.2.0", run_py=finto)
        uguale(tk_coppia.installato("tk-note"), True)
        uguale(tk_coppia.aperto("tk-note"), True)
        pdf = os.path.join(CARTELLA, "Preventivo 2026-001.pdf")
        with open(pdf, "wb") as fh:
            fh.write(b"%PDF-1.4 prova")
        uguale(tk_coppia.manda("tk-clienti", "tk-note", {"cosa": "documento", "importo": 12345}, pdf), True)
        arrivate = tk_coppia.ricevi("tk-note")
        uguale(len(arrivate), 1)
        m = arrivate[0]
        uguale((m["cosa"], m["importo"], m["da"], m["nome"]), ("documento", "12345", "tk-clienti",
                                                                "Preventivo 2026-001.pdf"))
        with open(m["percorso"], "rb") as fh:
            uguale(fh.read(), b"%PDF-1.4 prova")
        tk_coppia.finito(m)
        uguale(os.path.exists(m["percorso"]), False)
        uguale(tk_coppia.ricevi("tk-note"), [])
        tk_coppia.battito("tk-note", "1.2.0", run_py=finto, chiuso=True)
        uguale(tk_coppia.aperto("tk-note"), False)
        uguale(tk_coppia.comando_avvio(finto)[-1] if not getattr(_sys, "frozen", False) else finto, finto)
    finally:
        os.environ.clear()
        os.environ.update(vecchio)


@prova
def piu_listini():
    """Listini in più: ognuno tiene i suoi articoli; il principale non li tocca; si toglie un listino solo."""
    from tkclienti.modelli import ORIGINE_MANUALE, Articolo, nome_altro_listino
    from tkclienti.listino import leggi_listino
    from tkclienti.modelli import ORIGINE_LISTINO
    _, [(a, imp, s), _due] = due_dispositivi()
    a.scrivi_listino(leggi_listino(b"codice;descrizione;prezzo_listino\nP1;Principale;10\nX9;Comune;1\n",
                                   "p.csv", a.articoli_per_codice()).articoli)
    a.salva_articolo(Articolo(codice="M1", descrizione="A mano", prezzoListino=4, origine=ORIGINE_MANUALE))
    s.importa_altro_listino(b"codice;descrizione;prezzo_listino\nA1;Pompa;12\nX9;Comune nuovo;2\nM1;X;9\n",
                            "file.csv", "Moa gennaio")
    s.importa_altro_listino(b"codice;descrizione;prezzo_listino\nB1;Tubo;3\n", "file.csv", "Fornitore B")
    per = a.articoli_per_codice()
    uguale(sorted(per), ["A1", "B1", "M1", "P1", "X9"])
    uguale((per["X9"].prezzoListino, per["M1"].prezzoListino), (2.0, 4.0))
    uguale([(nome_altro_listino(o), n) for o, n in a.altri_listini()], [("Fornitore B", 1), ("Moa gennaio", 2)])
    # rileggere Moa senza A1 toglie solo A1; il principale riletto non riprende X9
    s.importa_altro_listino(b"codice;prezzo_listino\nX9;2\n", "file.csv", "Moa gennaio")
    s._importa_listino(b"codice;prezzo_listino\nP1;10\nX9;1\n", "p.csv", ORIGINE_LISTINO)
    per = a.articoli_per_codice()
    uguale(sorted(per), ["B1", "M1", "P1", "X9"])
    uguale(per["X9"].prezzoListino, 2.0)
    uguale(a.togli_altro_listino(a.altri_listini()[0][0]), 1)
    uguale(sorted(a.articoli_per_codice()), ["M1", "P1", "X9"])


if __name__ == "__main__":
    shutil.rmtree(CARTELLA, ignore_errors=True)
    print(f"\n{len(FATTI)} prove riuscite, {len(ERRORI)} fallite")
    sys.exit(1 if ERRORI else 0)
