"""Accettazione e dati del cliente: le stesse prove di test/accettazione_test.dart dell'app (campi «Nome: valore»,
coppia con tk-note che fa vincere il dato più recente, database, PDF da firmare) più la finestra vera.
Uso: python tests/test_accettazione.py [foto.png] (con QT_QPA_PLATFORM=offscreen va anche senza schermo)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TKCLIENTI_DATA"] = tempfile.mkdtemp(prefix="tkclienti-acc-")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tkclienti import app as tkapp  # noqa: E402
from tkclienti.campi_cliente import (Campo, aggiorna_campi, campi_compilati, campi_da_mostrare, completa_campi,  # noqa: E402
                                     leggi_campi, scrivi_campi, settore_da)
from tkclienti.backup import leggi_file_clienti, serializza_clienti  # noqa: E402
from tkclienti.modelli import Cliente, Intestazione  # noqa: E402

ERRORI = []


def ok(cond, testo):
    print(("OK   " if cond else "NO   ") + testo)
    if not cond:
        ERRORI.append(testo)


def prove_dati(a):
    l = leggi_campi("Targa: AB123CD\nKm:125.000\n\nNote")
    ok([f"{c.nome}={c.valore}" for c in l] == ["Targa=AB123CD", "Km=125.000", "Note="], "leggere i campi")
    ok(scrivi_campi([Campo("Tar:ga", "X\nY"), Campo(" ", "via")]) == "Tar ga: X Y", "scrivere i campi")
    ok(completa_campi("Targa: AB\nKm: ", "Targa: ZZ\nKm: 10\nColore: rosso") == "Targa: AB\nKm: 10\nColore: rosso",
       "completare: solo i vuoti")
    ok(aggiorna_campi("Targa: AB\nKm: 10", [Campo("km", "20"), Campo("Targa", ""), Campo("Modello", "Panda")])
       == "Targa: AB\nKm: 20\nModello: Panda", "aggiornare: i nuovi sostituiscono, i vuoti non cancellano")
    ok([c.nome for c in campi_compilati("Targa: AB\nKm: ")] == ["Targa"], "solo i compilati")
    s = settore_da("auto")
    ok(s.titolo_dati == "Vettura" and [c.nome for c in campi_da_mostrare("Km: 5\nColore: blu", s)]
       == ["Km", "Colore", "Targa", "Modello"], "i dati del settore si aggiungono")
    ok(settore_da("") is None and settore_da("boh").id == "generico", "settore vuoto o sconosciuto")
    # database e file dei clienti
    cid = a.salva_cliente(Cliente(nome="Mario", campi="Targa: AB123CD"))
    ok(a.cliente(cid).campi == "Targa: AB123CD" and a.cliente(cid).copia().campi == "Targa: AB123CD",
       "i dati si salvano nel database")
    cl, it = leggi_file_clienti(serializza_clienti([a.cliente(cid)], Intestazione()).byte)
    ok(cl[0].campi == "Targa: AB123CD", "e restano nel file dei clienti")
    ok(b'"campi"' not in serializza_clienti([Cliente(id=9, nome="Anna")], Intestazione()).byte,
       "senza dati il file resta quello di sempre")


def prove_coppia(a):
    from tkclienti import coppia
    cid = coppia.cliente_da_coppia(a, {"uid": "cart1", "nome": "Luca Verdi", "campi": "Targa: CD456EF\nKm: 80.000"})
    c = a.cliente(cid)
    ok(c.campi == "Targa: CD456EF\nKm: 80.000", "dalla cartella di tk-note arrivano i dati")
    ok(json.loads(coppia.cliente_coppia(c))["agg"] == str(c.updatedAt), "l'ultima modifica viaggia")
    coppia.cliente_da_coppia(a, {"uid": "cart1", "campi": "Targa: CD 456 EF\nKm: 50.000\nColore: rosso", "agg": "1"})
    c = a.cliente(cid)
    ok([f"{x.nome}={x.valore}" for x in campi_compilati(c.campi)] == ["Targa=CD456EF", "Km=80.000", "Colore=rosso"],
       "dati vecchi: riempiono solo i vuoti")
    coppia.cliente_da_coppia(a, {"uid": "cart1", "campi": "Targa: CD456EF\nKm: 95.000", "agg": str(c.updatedAt + 1000)})
    c = a.cliente(cid)
    ok(next(x.valore for x in leggi_campi(c.campi) if x.nome == "Km") == "95.000", "dati più recenti: i km arrivano")
    prima = c.updatedAt
    coppia.cliente_da_coppia(a, {"uid": "cart1", "campi": "Targa: CD456EF\nKm: 95.000", "agg": str(prima + 5000)})
    ok(a.cliente(cid).updatedAt == prima, "dati uguali: niente da salvare")
    # le vetture viaggiano in «mezzi» (campi vuoto per le versioni di prima); una seconda si aggiunge
    m = json.loads(coppia.cliente_coppia(a.cliente(cid)))
    ok(m["campi"] == "" and m["mezzi"] == a.cliente(cid).campi, "vetture in «mezzi»")
    coppia.cliente_da_coppia(a, {"uid": "cart1", "mezzi": "Targa: ZZ999ZZ\nModello: Fiat Panda", "agg": "1"})
    from tkclienti.campi_cliente import leggi_mezzi, nome_mezzo
    ok([nome_mezzo(x) for x in leggi_mezzi(a.cliente(cid).campi)] == ["CD456EF · 95.000", "ZZ999ZZ · Fiat Panda"],
       "seconda vettura aggiunta")
    # l'intestazione dell'attività passa con la rubrica
    class Imp:
        intestazione = Intestazione(ragioneSociale="Officina Bianchi")
        agg_intestazione = 7
        valori = {}

        def salva_intestazione(self, i, agg=None):
            self.intestazione, self.agg_intestazione = i, agg

        def setValue(self, k, v):  # noqa: N802
            self.valori[k] = v
    imp = Imp()
    r = coppia.rubrica(a, imp)
    ok(len(r) == 4 and r[2]()["ragioneSociale"] == "Officina Bianchi" and r[2]()["agg"] == "7",
       "la rubrica porta l'intestazione")
    r[3]({"ragioneSociale": "Officina Nuova", "agg": "99"})
    ok(imp.intestazione.ragioneSociale == "Officina Nuova" and imp.agg_intestazione == 99
       and imp.valori.get("intestazione_arrivata") is True, "l'intestazione arrivata si salva")


def prova_pdf(cartella):
    from datetime import datetime
    from tkclienti.pdf_accettazione import crea_pdf, nome_file_accettazione
    c = Cliente(nome="Luca", cognome="Verdi", telefono="333 1111111", citta="Napoli")
    it = Intestazione(ragioneSociale="Officina Bianchi", piva="01234567890", citta="Napoli", telefono="081 555")
    p = crea_pdf(c, [Campo("Targa", "CD456EF"), Campo("Modello", "Fiat Panda"), Campo("Km", "95.000")],
                 ["Tagliando", "Controllo freni"], it, os.path.join(cartella, "accettazione.pdf"),
                 datetime(2026, 12, 12), "Vettura", "Vibra in autostrada sopra i 100 all'ora.\nSpia motore accesa a freddo.")
    b = open(p, "rb").read()
    ok(b.startswith(b"%PDF") and len(b) > 5000, "PDF dell'accettazione")
    ok(nome_file_accettazione(c, datetime(2026, 12, 12)) == "Accettazione_2026-12-12_Verdi.pdf", "nome del file")
    lunga = crea_pdf(c, [], [f"Lavoro numero {i}" for i in range(1, 41)], it,
                     os.path.join(cartella, "accettazione-lunga.pdf"), datetime(2026, 12, 12))
    ok(os.path.getsize(lunga) > len(b), "PDF lungo, su più pagine")
    return p


def _nel_dialogo(fai):
    """fai(d) appena si apre la finestra modale (exec blocca: si entra col timer)."""
    def prova(n=0):
        d = QApplication.activeModalWidget()
        if d is None and n < 60:
            QTimer.singleShot(50, lambda: prova(n + 1))
        elif d is not None:
            fai(d)
    QTimer.singleShot(50, prova)


def _premi(d, testo):
    from PySide6.QtWidgets import QPushButton
    next(b for b in d.findChildren(QPushButton) if b.text().strip() == testo).click()


def prove_finestra(q, foto=None):
    from tkclienti import coppia
    from tkclienti.accettazione import PaginaAccettazione
    from tkclienti.impostazioni import Impostazioni
    coppia._strada = lambda ctx: None  # nella prova tk-note non si apre e non si manda niente
    from tkclienti.util import Settings
    imp = Impostazioni(Settings())
    imp.imposta_settore("auto")
    imp.salva_intestazione(Intestazione(ragioneSociale="Officina Bianchi", piva="01234567890"))
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(imp, a)
    w.resize(1280, 860)
    w.show()
    q.processEvents()
    esistente = a.salva_cliente(Cliente(nome="Anna", cognome="Neri", telefono="333 2222222",
                                        campi="Targa: ZZ999ZZ\nKm: 10.000"))
    w.accettazione()
    p = w._pagina_attuale()
    ok(isinstance(p, PaginaAccettazione), "si apre l'accettazione")
    ok([d.nome for d in p.editor.dati] == ["Targa", "Modello", "Km"], "i dati della vettura da compilare")
    p.f["nome"].e.setText("Luca")
    p.f["cognome"].e.setText("Verdi")
    p.f["telefono"].e.setText("333 1111111")
    p.editor.dati[0].valore = "CD456EF"
    p.editor.dati[2].valore = "80.000"
    p.problema.e.setPlainText("Vibra in autostrada")
    p.lavori.e.setPlainText("Tagliando\nControllo freni")
    q.processEvents()
    # i valori anche nelle caselle, come se li avesse scritti
    p.editor.ridisegna()
    q.processEvents()
    if foto:
        w.grab().save(foto)
        print("foto:", foto)
    _nel_dialogo(lambda d: (d.grab().save(foto.replace(".png", "-fatta.png")) if foto else None, _premi(d, "Chiudi")))
    p._salva()
    c = next((x for x in a.clienti if x.nominativo == "Luca Verdi"), None)
    ok(c is not None and c.telefono == "333 1111111", "l'accettazione crea il cliente")
    dati = {x.nome: x.valore for x in leggi_campi(c.campi)} if c else {}
    ok(dati.get("Targa") == "CD456EF" and dati.get("Km") == "80.000", f"i dati del cliente salvati ({dati})")
    from tkclienti.util import data_dir
    pdf = os.path.join(data_dir(), "accettazioni")
    ok(os.path.isdir(pdf) and any(n.startswith("Accettazione_") for n in os.listdir(pdf)), "PDF creato")
    ok(type(w._pagina_attuale()).__name__ == "PaginaCliente", "poi si apre la scheda del cliente")
    if foto:
        q.processEvents()
        w.grab().save(foto.replace(".png", "-cliente.png"))
    # seconda accettazione di un cliente che c'era già: i km nuovi sostituiscono, niente doppioni
    w.accettazione(a.cliente(esistente))
    p = w._pagina_attuale()
    ok(p.f["cognome"].testo() == "Neri" and [d.valore for d in p.editor.dati][:1] == ["ZZ999ZZ"],
       "cliente già noto: i suoi dati sono già scritti")
    next(d for d in p.editor.dati if d.nome == "Km").valore = "12.500"
    _nel_dialogo(lambda d: _premi(d, "Chiudi"))
    p._salva()
    anna = [x for x in a.clienti if x.nominativo == "Anna Neri"]
    dati = {x.nome: x.valore for x in leggi_campi(anna[0].campi)}
    ok(len(anna) == 1 and dati.get("Km") == "12.500" and dati.get("Targa") == "ZZ999ZZ", "km aggiornati, un cliente")
    # terza accettazione: una vettura nuova si aggiunge all'archivio del cliente
    w.accettazione(a.cliente(esistente))
    p = w._pagina_attuale()
    ok(p.scelta.count() == 2 and p.scelta.itemText(0) == "ZZ999ZZ · 12.500", "la vettura del cliente si sceglie")
    p.scelta.setCurrentIndex(p.scelta.count() - 1)
    q.processEvents()
    next(d for d in p.editor.dati if d.nome == "Targa").valore = "AA111BB"
    next(d for d in p.editor.dati if d.nome == "Modello").valore = "Opel Meriva"
    p.editor.ridisegna()
    if foto:
        from PySide6.QtTest import QTest
        QTest.qWait(800)
        w.grab().save(foto.replace(".png", "-vettura-nuova.png"))
    _nel_dialogo(lambda d: _premi(d, "Chiudi"))
    p._salva()
    from tkclienti.campi_cliente import leggi_mezzi, nome_mezzo
    ok([nome_mezzo(x) for x in leggi_mezzi(a.cliente(esistente).campi)] == ["ZZ999ZZ · 12.500", "AA111BB · Opel Meriva"],
       "due vetture nell'archivio del cliente")
    # il modulo del cliente ha solo i suoi dati: le vetture restano nascoste e non si perdono
    w.modifica_cliente(a.cliente(esistente))
    m = w._pagina_attuale()
    ok(not hasattr(m, "editor"), "modulo del cliente senza vetture")
    if foto:
        q.processEvents()
        w.grab().save(foto.replace(".png", "-modulo.png"))
    m._salva()
    ok(len(leggi_mezzi(a.cliente(esistente).campi)) == 2, "le vetture restano dopo la modifica del cliente")
    if foto:
        w.sezione("home")
        q.processEvents()
        w.grab().save(foto.replace(".png", "-home.png"))
        w.sezione("impostazioni")
        from PySide6.QtTest import QTest
        QTest.qWait(800)
        w.grab().save(foto.replace(".png", "-impostazioni.png"))
    w.close()


if __name__ == "__main__":
    q = tkapp._prepara_app()
    from tkclienti.archivio import Archivio, apri_database
    cartella = tempfile.mkdtemp(prefix="tkclienti-acc-db-")
    a = Archivio(apri_database(os.path.join(cartella, "prova.db")))
    a.ricarica()
    prove_dati(a)
    prove_coppia(a)
    print("pdf:", prova_pdf(cartella))
    prove_finestra(q, sys.argv[1] if len(sys.argv) > 1 else None)
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    sys.exit(1 if ERRORI else 0)
