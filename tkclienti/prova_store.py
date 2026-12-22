"""Collaudo della versione Store dentro il suo pacchetto: tk-clienti.exe --prova-store <prima|alias|dopo|nuovo> <cartella>.

Scrive <fase>.json nella cartella. I dati «del sito» e il finto tk-note li prepara tests/prepara_store.py; da fuori
del pacchetto guarda .github/workflows/store-prova.yml."""
import json
import os
import sys
import traceback
import urllib.parse


def run(fase, cartella):
    from tkclienti import VERSION, coppia, lingua, sincro, store, tk_coppia, vault
    from tkclienti.app import _prepara_app, apri_archivio
    from tkclienti.modelli import Cliente
    from tkclienti.util import data_dir
    esito = {"fase": fase, "versione": VERSION}

    def prova(nome, f):
        try:
            esito[nome] = f()
        except Exception:  # noqa: BLE001
            esito[nome] = "ERRORE " + traceback.format_exc()[-700:]

    def fine():
        tmp = os.path.join(cartella, fase + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(esito, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(cartella, fase + ".json"))
        sys.stdout = sys.stderr = None
        os._exit(0)

    prova("da_store", store.da_store)
    prova("id_app", store.id_app)
    prova("eseguibile", store.eseguibile)
    esito["cartella_dati"] = data_dir()
    if fase == "alias":  # aperto da fuori, come fa tk-note
        fine()
    app = _prepara_app()
    archivio = apri_archivio()
    sito = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "tk-clienti", "Dati")

    def clienti():
        return {c.cognome for c in archivio.clienti}
    prova("dati_del_sito", lambda: os.path.normcase(data_dir()) == os.path.normcase(sito))
    prova("clienti_del_sito", lambda: "Rossi" in clienti())
    prova("lingua_del_sito", lambda: lingua.LINGUA == "it")  # chi usava già tk-clienti resta in italiano
    if fase in ("prima", "nuovo"):
        prova("scrive_dati", lambda: archivio.salva_cliente(Cliente(nome="Prova", cognome="Store àèìòù")) > 0)
    else:
        prova("dati_conservati", lambda: {"Rossi", "Store àèìòù"} <= clienti())
    def icona():
        """Dentro il pacchetto: identità dell'app e collegamento sul Desktop (creato e subito cancellato)."""
        from tkclienti import tk_icona_store
        if not tk_icona_store.id_app():
            return False
        f = tk_icona_store.crea("tk-clienti-prova", "prova")
        ok = os.path.isfile(f)
        if ok:
            os.remove(f)
        return ok
    prova("icona_desktop", icona)
    prova("certificati", lambda: len(sincro._contesto_ssl().get_ca_certs()) > 50)

    def segreti():
        """La chiave di Google Drive, cifrata da Windows: dopo l'aggiornamento si legge ancora."""
        if fase != "dopo":
            vault.set_secret("prova-store", "chiave àè")
        return vault.get_secret("prova-store") == "chiave àè"
    prova("segreti", segreti)

    def accesso():
        """Accesso vero fino alla pagina di Google; il ritorno su 127.0.0.1 lo fa un altro processo, come il browser."""
        def browser(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            t = os.path.join(cartella, "login.tmp")
            with open(t, "w", encoding="utf-8") as fh:
                fh.write(f"{q['redirect_uri'][0]}/?error=access_denied&state={q['state'][0]}")
            os.replace(t, os.path.join(cartella, f"login-{fase}.txt"))
            return True
        try:
            sincro.AccessoGoogle(vault).collega(apri_browser=browser, attesa=60)
        except sincro.Frase as e:
            esito["accesso_risposta"] = str(e)
            return str(e) == lingua.T("Collegamento annullato.")
        return False
    if fase == "prima":
        prova("accesso_google", accesso)

    def con_tk_note():
        coppia.battito()
        esito["comando"] = tk_coppia.info("tk-clienti")["comando"]
        return tk_coppia.installato("tk-note") and tk_coppia.manda("tk-clienti", "tk-note", {"cosa": "cliente"})
    prova("coppia_con_tk_note", con_tk_note)

    def pdf():
        from tkclienti import demo
        from tkclienti.impostazioni import Impostazioni
        from tkclienti.pdf import crea_pdf
        from tkclienti.util import Settings
        if not archivio.preventivi:
            demo.riempi(archivio, Impostazioni(Settings()))
        p, righe = archivio.preventivo_con_righe(archivio.preventivi[0].id)
        f = os.path.join(cartella, fase + ".pdf")
        crea_pdf(p, archivio.cliente(p.clienteId), righe, Impostazioni(Settings()).intestazione, f)
        return os.path.getsize(f) > 2000
    prova("pdf", pdf)
    app.processEvents()
    fine()
