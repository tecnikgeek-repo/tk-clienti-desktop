"""Dati del cliente (le vetture): le stesse prove di test/dati_cliente_test.dart dell'app (campi «Nome: valore»,
coppia con tk-note che fa vincere il dato più recente, database) più la finestra vera.
Uso: python tests/test_dati_cliente.py [foto.png] (con QT_QPA_PLATFORM=offscreen va anche senza schermo)."""
import json
import os
import sys
import tempfile

os.environ.setdefault("TKCLIENTI_LINGUA", "it")  # le prove confrontano i testi italiani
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


def prove_finestra(q, foto=None):
    """Niente accettazione in tk-clienti (si fa in tk-note): il cliente ha solo i suoi dati, le vetture arrivate da
    tk-note restano nascoste e non si perdono modificando il cliente."""
    from PySide6.QtWidgets import QPushButton
    from tkclienti import coppia
    from tkclienti.campi_cliente import leggi_mezzi
    from tkclienti.impostazioni import Impostazioni
    from tkclienti.util import Settings
    coppia._strada = lambda ctx: None  # nella prova tk-note non si apre e non si manda niente
    imp = Impostazioni(Settings())
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(imp, a)
    w.resize(1280, 860)
    w.show()
    q.processEvents()
    esistente = a.salva_cliente(Cliente(nome="Anna", cognome="Neri", telefono="333 2222222",
                                        campi="Targa: ZZ999ZZ\nKm: 10.000\n\nTarga: AB123CD"))
    ok(not hasattr(w, "accettazione"), "niente accettazione in tk-clienti")
    w.apri_cliente(esistente)
    q.processEvents()
    testi = [b.text().strip() for b in w.findChildren(QPushButton)]
    ok("Accettazione" not in testi, f"nessun tasto Accettazione ({[t for t in testi if 'ccett' in t]})")
    w.modifica_cliente(a.cliente(esistente))
    m = w._pagina_attuale()
    ok(not hasattr(m, "editor"), "modulo del cliente senza vetture")
    m._salva()
    ok(len(leggi_mezzi(a.cliente(esistente).campi)) == 2, "le vetture restano dopo la modifica del cliente")
    # Impostazioni: con la colonna di sinistra più lunga, il campo della nota in fondo al PDF non si stira
    w.sezione("impostazioni")
    from PySide6.QtWidgets import QWidget
    pi = w._pagina_attuale() if hasattr(w, "_pagina_attuale") else w.radici["impostazioni"]
    riempi = QWidget()
    riempi.setFixedHeight(900)
    pi.box_su.addWidget(riempi)
    for _ in range(5):
        q.processEvents()
    cn = pi.campi["noteFooter"]
    ok(cn.height() <= cn.sizeHint().height() + 4, f"nota in fondo al PDF senza vuoti ({cn.height()} px)")
    if foto:
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QScrollArea
        for s in w.findChildren(QScrollArea):
            if s.isAncestorOf(cn):
                s.verticalScrollBar().setValue(cn.mapTo(s.widget(), QPoint(0, 0)).y() - 350)
        q.processEvents()
        w.grab().save(foto.replace(".png", "-impostazioni.png"))
    if foto:
        w.sezione("home")
        q.processEvents()
        w.grab().save(foto.replace(".png", "-home.png"))
    w.close()


if __name__ == "__main__":
    q = tkapp._prepara_app()
    from tkclienti.archivio import Archivio, apri_database
    cartella = tempfile.mkdtemp(prefix="tkclienti-acc-db-")
    a = Archivio(apri_database(os.path.join(cartella, "prova.db")))
    a.ricarica()
    prove_dati(a)
    prove_coppia(a)
    prove_finestra(q, sys.argv[1] if len(sys.argv) > 1 else None)
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    sys.exit(1 if ERRORI else 0)
