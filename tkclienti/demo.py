"""Dati d'esempio e foto delle schermate per la prova del pacchetto (--selftest <base.png>): una foto per pagina e
un file «<base>-esito.txt» con OK o gli errori trovati."""
import os
import random
from datetime import datetime, timedelta

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from tkclienti.modelli import (ORIGINE_LISTINO, Articolo, Cliente, ConfigCommissione, Intestazione, Preventivo,
                               RigaPreventivo, calcola_totali)

CLIENTI = [
    ("Mario", "Rossi", "333 1234567", "mario.rossi@esempio.it", "Via Roma 12", "80100", "Napoli", "NA"),
    ("Laura", "Bianchi", "347 7654321", "laura@esempio.it", "Corso Italia 5", "00100", "Roma", "RM"),
    ("Edilizia Verde srl", "", "081 5550000", "info@ediliziaverde.it", "Via dei Mille 40", "80121", "Napoli", "NA"),
    ("Giuseppe", "Esposito", "320 1112233", "", "Via Toledo 200", "80134", "Napoli", "NA"),
    ("Anna", "Romano", "339 9988776", "anna.romano@esempio.it", "Piazza Garibaldi 3", "20100", "Milano", "MI"),
    ("Bar Centrale", "", "081 4443322", "barcentrale@esempio.it", "Via Chiaia 18", "80132", "Napoli", "NA"),
]

ARTICOLI = [
    ("RUB-001", "Rubinetto miscelatore cucina cromato", 89.0, 62.0, 14),
    ("RUB-002", "Rubinetto lavabo monocomando", 64.0, 44.8, 8),
    ("PIA-010", "Piatto doccia 80x120 ardesia bianco", 320.0, 224.0, 3),
    ("BOX-120", "Box doccia cristallo 6 mm 120 cm", 540.0, 378.0, 2),
    ("SAN-100", "Vaso sospeso con sedile rallentato", 210.0, 147.0, 5),
    ("SAN-101", "Bidet sospeso", 160.0, 112.0, 5),
    ("CAS-400", "Cassetta di scarico incasso", 135.0, 94.5, 0),
    ("PIA-020", "Piastrella gres 60x60 grigio (mq)", 32.0, 22.4, 120),
    ("COL-005", "Colla per piastrelle C2TE 25 kg", 18.0, 12.6, 40),
    ("MAN-001", "Manodopera posa (ora)", 35.0, 35.0, 0),
]


def riempi(archivio, impostazioni):
    random.seed(7)
    impostazioni.salva_intestazione(Intestazione(
        ragioneSociale="Idraulica Esempio di Paolo Neri", indirizzo="Via Garibaldi 1", cap="80100", citta="Napoli",
        provincia="NA", piva="01234567890", telefono="081 0000000", email="info@idraulicaesempio.it",
        iban="IT60X0542811101000000123456", noteFooter="Preventivo valido 30 giorni. Prezzi IVA esclusa."))
    impostazioni.salva_commissione(ConfigCommissione(5.0))
    ids = []
    for nome, cognome, tel, email, ind, cap, citta, prov in CLIENTI:
        ids.append(archivio.salva_cliente(Cliente(nome=nome, cognome=cognome, telefono=tel, email=email,
                                                  indirizzo=ind, cap=cap, citta=citta, provincia=prov)))
    articoli = [Articolo(codice=c, descrizione=d, prezzoListino=l, prezzoRivenditore=r, giacenza=g,
                         origine=ORIGINE_LISTINO) for c, d, l, r, g in ARTICOLI]
    archivio.scrivi_listino(articoli)
    archivio.ricarica()
    tutti = archivio.tutti_articoli()
    oggi = datetime.now()
    stati = ["BOZZA", "INVIATO", "ACCETTATO", "ACCETTATO", "RIFIUTATO", "INVIATO"]
    for i in range(22):
        giorni = random.randint(0, 330) if i > 3 else i * 2
        data = oggi - timedelta(days=giorni)
        righe = []
        for k, a in enumerate(random.sample(tutti, random.randint(2, 5))):
            righe.append(RigaPreventivo(ordine=k, codice=a.codice, descrizione=a.descrizione,
                                        quantita=random.choice([1, 1, 2, 3, 10]), unitaMisura=a.unitaMisura,
                                        prezzoUnitario=a.prezzoRivenditore, articoloId=a.id))
        imp, iva, tot = calcola_totali(righe, 22.0, 0.0)
        p = Preventivo(numero=f"{data.year}-{i + 1:03d}", clienteId=ids[i % len(ids)],
                       data=int(data.timestamp() * 1000), totaleImponibile=imp, totaleIva=iva, totale=tot,
                       stato=stati[i % len(stati)], note="Consegna entro 15 giorni lavorativi." if i % 3 == 0 else "")
        archivio.salva_preventivo(p, righe)
    archivio.ricarica()


def foto(app, win, base):
    """Una foto per schermata: base-home.png, base-clienti.png, …"""
    radice, est = os.path.splitext(base)
    win.resize(1360, 860)
    win.show()
    a = win.archivio
    rossi = next(c for c in a.clienti if c.cognome == "Rossi")
    prev = next(p for p in a.preventivi if p.clienteId == rossi.id)
    art = a.articolo_per_codice("RUB-001")
    passi = []
    errori = []

    def passo(f, nome):
        passi.append((f, nome))

    passo(lambda: win.sezione("home"), "home")
    passo(lambda: win.sezione("clienti"), "clienti")
    passo(lambda: win.apri_cliente(rossi.id), "cliente")
    passo(lambda: win.modifica_cliente(rossi), "modifica-cliente")
    passo(lambda: win.sezione("preventivi"), "preventivi")
    passo(lambda: win.apri_preventivo(prev.id), "preventivo")
    passo(lambda: win.modifica_preventivo(prev.id), "modulo-preventivo")
    passo(lambda: win.sezione("magazzino"), "magazzino")
    passo(lambda: win.apri_articolo(art.id), "articolo")
    passo(lambda: win.sezione("andamento"), "andamento")
    passo(lambda: win.radici["andamento"]._scegli(10), "andamento-barra")
    passo(lambda: win.sezione("impostazioni"), "impostazioni")

    def collega():
        from tkclienti.archivio import CLIENTI, LISTINO, PREVENTIVI
        from tkclienti.listino import scrivi_xlsx
        cartella = os.path.dirname(os.path.abspath(base))
        s = win.sincronia
        for d in (CLIENTI, PREVENTIVI):
            e = s.collega_nuovo(d, os.path.join(cartella, f"{d}.json"))
            if not e.ok:
                errori.append(f"collega {d}: {e.messaggio}")
        xlsx = os.path.join(cartella, "listino.xlsx")
        with open(xlsx, "wb") as fh:
            fh.write(scrivi_xlsx(a.tutti_articoli()))
        e = s.collega_listino(xlsx)
        if not e.ok:
            errori.append(f"collega listino: {e.messaggio}")
        win.aggiorna_tutto()
        win._stato_sync()
    passo(collega, "impostazioni-collegate")
    passo(lambda: win.radici["impostazioni"].scroll.verticalScrollBar().setValue(10000), "impostazioni-sotto")
    passo(lambda: (win.sezione("home"), win.avvisa("Preventivo eliminato", ("Annulla", lambda: None))), "avviso")

    def dati_scelti():
        """Dati degli articoli scelti nelle Impostazioni: colonne in più del listino, nell'ordine deciso."""
        x = a.articolo_per_codice("RUB-001")
        x.campi = "Marca: Caleffi\nModello: Serie 500\nColore: giallo"
        a.scrivi_listino([x])
        win.impostazioni.aggiungi_colonne_listino(["Marca", "Modello", "Colore"])
        win.impostazioni.salva_campi_listino(["codice", "prezzo", "col:Marca", "descrizione", "col:Modello"])
        win.sezione("magazzino")
        win.radici["magazzino"].aggiorna()
    passo(dati_scelti, "magazzino-dati-scelti")
    passo(lambda: win.apri_articolo(art.id), "articolo-dati-scelti")
    passo(lambda: (win.sezione("impostazioni"), win.radici["impostazioni"].aggiorna(),
                   win.radici["impostazioni"].scroll.verticalScrollBar().setValue(1100)), "impostazioni-dati-articoli")

    def pdf():
        from tkclienti.pdf import crea_pdf
        righe = a.preventivo_con_righe(prev.id)[1]
        out = f"{radice}-preventivo.pdf"
        crea_pdf(prev, rossi, righe, win.impostazioni.intestazione, out)
        if not os.path.isfile(out) or os.path.getsize(out) < 2000:
            errori.append("PDF del preventivo non creato")

    def scatta(nome):
        QApplication.processEvents()
        win.grab().save(f"{radice}-{nome}{est}")

    def avanti(i=0):
        if i > 0:
            scatta(passi[i - 1][1])
        if i >= len(passi):
            try:
                pdf()
            except Exception as e:  # noqa: BLE001
                errori.append(f"PDF: {e!r}")
            with open(f"{radice}-esito.txt", "w", encoding="utf-8") as fh:
                fh.write("OK" if not errori else "; ".join(errori))
            app.quit()
            return
        try:
            passi[i][0]()
        except Exception as e:  # noqa: BLE001
            import traceback
            errori.append(f"passo {passi[i][1]}: {e!r} {traceback.format_exc()[-400:]}")
        QTimer.singleShot(700, lambda: avanti(i + 1))
    QTimer.singleShot(500, avanti)
    app.exec()
