"""Dati d'esempio e foto delle schermate per la prova del pacchetto (--selftest <base.png>): una foto per pagina e
un file «<base>-esito.txt» con OK o gli errori trovati."""
import os
import random
from datetime import datetime, timedelta

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from tkclienti import demo_dati
from tkclienti.lingua import LINGUA
from tkclienti.modelli import (ORIGINE_LISTINO, Articolo, Cliente, ConfigCommissione, Intestazione, Preventivo,
                               RigaPreventivo, calcola_totali)

D = demo_dati.DATI[LINGUA]
IVA = {"en": 20.0, "fr": 20.0, "es": 21.0, "zh": 13.0}.get(LINGUA, 22.0)


def riempi(archivio, impostazioni):
    random.seed(7)
    nome, ind, cap, citta, prov, email, iban, piede = D["attivita"]
    impostazioni.salva_intestazione(Intestazione(
        ragioneSociale=nome, indirizzo=ind, cap=cap, citta=citta, provincia=prov,
        piva="01234567890" if LINGUA == "it" else "", email=email, iban=iban, noteFooter=piede))
    impostazioni.salva_commissione(ConfigCommissione(5.0))
    ids = []
    for nome, cognome, email, ind, cap, citta, prov in D["clienti"]:
        ids.append(archivio.salva_cliente(Cliente(nome=nome, cognome=cognome, email=email,
                                                  indirizzo=ind, cap=cap, citta=citta, provincia=prov)))
    articoli = [Articolo(codice=c, descrizione=d, prezzoListino=l, prezzoRivenditore=r, giacenza=g,
                         origine=ORIGINE_LISTINO) for c, d, l, r, g in demo_dati.articoli(LINGUA)]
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
        imp, iva, tot = calcola_totali(righe, IVA, 0.0)
        p = Preventivo(numero=f"{data.year}-{i + 1:03d}", clienteId=ids[i % len(ids)],
                       data=int(data.timestamp() * 1000), totaleImponibile=imp, totaleIva=iva, totale=tot,
                       ivaPercentuale=IVA, commissionePerc=5.0,
                       stato=stati[i % len(stati)], note=D["note"] if i % 3 == 0 else "")
        archivio.salva_preventivo(p, righe)
    archivio.ricarica()


def foto(app, win, base):
    """Una foto per schermata: base-home.png, base-clienti.png, …"""
    radice, est = os.path.splitext(base)
    win.resize(1360, 860)
    win.show()
    a = win.archivio
    rossi = next(c for c in a.clienti if c.cognome == D["clienti"][0][1])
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
        x.campi = "\n".join(f"{k}: {v}" for k, v in D["campi"])
        a.scrivi_listino([x])
        win.impostazioni.aggiungi_colonne_listino([k for k, _ in D["campi"]])
        win.impostazioni.salva_campi_listino(["codice", "prezzo", f"col:{D['campi'][0][0]}", "descrizione", f"col:{D['campi'][1][0]}"])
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
