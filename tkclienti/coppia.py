"""tk-clienti e tk-note in coppia: il PDF del preventivo, il conto da incassare e la cartella del cliente vanno in
tk-note; da tk-note arriva la richiesta di fare un preventivo. Strada: tk-note su questo computer → cartella comune
(tk_coppia.py, uguale nei due programmi) e si apre subito; su un altro dispositivo con lo stesso account Google →
messaggio nello spazio Google (tk_coppia_nuvola.py, uguale nei due programmi e nelle app); altrimenti si consiglia."""
import json
import os
import re

from tkclienti import APP_NAME, VERSION
from tkclienti import tk_coppia, tk_coppia_nuvola as nuvola
from tkclienti.modelli import Cliente
from tkclienti.lingua import T
from tkclienti.store import da_store

TK_NOTE = "tk-note"
PAGINA_SOFTWARE = "https://pietrodefilippis.it/software/"


def _comando_store():
    """Versione del Microsoft Store: tk-note ci apre con l'alias (AppxManifest.xml, «tk-clienti.exe»), che c'è finché
    il pacchetto è installato e si avvia come un programma qualsiasi, anche da tk-note scaricato dal sito. Il file
    dentro WindowsApps non si può avviare da fuori del pacchetto."""
    from tkclienti import store
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Microsoft", "WindowsApps")
    famiglia = store.famiglia()
    alias = os.path.join(base, famiglia, "tk-clienti.exe") if famiglia else ""
    return [alias if alias and os.path.lexists(alias) else os.path.join(base, "tk-clienti.exe")]


if da_store():
    tk_coppia.comando_avvio = lambda run_py=None: _comando_store()
    # dallo Store si propone tk-note dello Store, mai un programma da scaricare
    PAGINA_SOFTWARE = "ms-windows-store://search/?query=tk-note%20TecnikGeek"


def numero_whatsapp(tel):
    """Solo cifre, col prefisso: «333 1234567» → «393331234567», «+41 79…» resta svizzero."""
    t = (tel or "").strip()
    d = re.sub(r"\D", "", t)
    if not d:
        return ""
    if t.startswith("+"):
        return d
    if d.startswith("00"):
        return d[2:]
    if d.startswith("39") and len(d) >= 11:
        return d
    if d.startswith("3") or d.startswith("0"):
        return "39" + d
    return d


def contatta(ctx, telefono):
    """Il numero di un cliente: si sceglie se chiamare, scrivere su WhatsApp o mandare un SMS (come sul telefono)."""
    from tkclienti.comuni import apri_url
    from tkclienti.grafica import scegli
    v = scegli(ctx.finestra, telefono, [("tel", "telefono", T("Chiama")), ("wa", "chat", T("Scrivi su WhatsApp")),
                                         ("sms", "posta", T("Manda un SMS"))])
    n = "".join(ch for ch in telefono if ch.isdigit() or ch == "+")
    if v == "tel":
        apri_url("tel:" + n)
    elif v == "sms":
        apri_url("sms:" + n)
    elif v == "wa":
        apri_url(f"https://api.whatsapp.com/send?phone={numero_whatsapp(telefono)}")


# ───────────────────────── il cliente tra le due app ─────────────────────────

_CAMPI = ("uid", "rif", "nome", "telefono", "email", "indirizzo", "campi", "mezzi", "agg")


def cliente_coppia(c):
    """uid = il cliente qui, rif = la sua cartella in tk-note (se si conosce già)."""
    return json.dumps({"uid": c.uid, "rif": c.rifNote, "nome": c.nominativo, "telefono": c.telefono, "email": c.email,
                       "indirizzo": c.indirizzo_completo,
                       # «campi» vuoto: le versioni di prima lo leggevano come una vettura sola
                       "campi": "", "mezzi": c.campi, "agg": str(c.updatedAt)},
                      ensure_ascii=False)


def leggi_cliente_coppia(t):
    try:
        m = json.loads(t or "")
        return {k: str(m.get(k) or "").strip() for k in _CAMPI}
    except (ValueError, AttributeError):
        return {k: "" for k in _CAMPI}


def _normale(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def _cifre(s):
    """Le ultime 9 cifre: «+39 333 1234567» e «3331234567» sono lo stesso numero."""
    d = re.sub(r"\D", "", s or "")
    return d[-9:] if len(d) > 9 else d


def cliente_da_coppia(archivio, x, aggiorna=False):
    """Il cliente arrivato da tk-note: prima il legame (uid), poi lo stesso nome (nei due ordini), poi lo stesso
    telefono, altrimenti uno nuovo. Il legame con la cartella si ricorda. I contatti che mancano si completano,
    quelli già scritti non si toccano; gli altri dati (Targa, Km…) più recenti di quelli di qui, o arrivati con
    un'accettazione (aggiorna), sostituiscono i vecchi. Restituisce l'id."""
    from tkclienti.campi_cliente import leggi_mezzi, scrivi_mezzi, unisci_mezzi
    x = {k: x.get(k, "") for k in _CAMPI}
    if x["mezzi"]:  # le vetture viaggiano in «mezzi» (dalla 1.4.10); prima una sola in «campi»
        x["campi"] = x["mezzi"]
    trovato = trova_cliente_da_coppia(archivio, x)
    if trovato is None:
        return archivio.salva_cliente(Cliente(uid=_uid_da(archivio, x["uid"]), nome=x["nome"] or "Cliente",
                                              telefono=x["telefono"], email=x["email"], indirizzo=x["indirizzo"],
                                              rifNote=x["uid"], campi=scrivi_mezzi(leggi_mezzi(x["campi"]))))
    cambiato = False
    try:
        piu_nuovo = aggiorna or int(x["agg"] or 0) > int(trovato.updatedAt or 0)
    except ValueError:
        piu_nuovo = aggiorna
    # le vetture: quelle nuove si aggiungono; per le altre i dati più recenti sostituiscono, i vecchi riempiono i vuoti
    campi = unisci_mezzi(trovato.campi, x["campi"], piu_nuovo)
    if campi != scrivi_mezzi(leggi_mezzi(trovato.campi)):
        trovato.campi, cambiato = campi, True
    if x["uid"] and trovato.rifNote != x["uid"]:
        trovato.rifNote, cambiato = x["uid"], True
    if not trovato.telefono.strip() and x["telefono"]:
        trovato.telefono, cambiato = x["telefono"], True
    if not trovato.email.strip() and x["email"]:
        trovato.email, cambiato = x["email"], True
    if not trovato.indirizzo_completo and x["indirizzo"]:
        trovato.indirizzo, cambiato = x["indirizzo"], True
    return archivio.salva_cliente(trovato) if cambiato else trovato.id


def _uid_da(archivio, uid):
    """Il codice del cliente nuovo = quello della cartella di tk-note: se due dispositivi ricevono lo stesso cliente
    insieme creano lo stesso record e la sincronizzazione lo fonde (prima nascevano due clienti uguali)."""
    if not uid or any(c.uid == uid for c in archivio.clienti) or uid in archivio.eliminati:
        return ""
    return uid


def unisci_doppioni(archivio):
    """I doppioni nati prima della 1.4.5, quando due dispositivi ricevevano lo stesso cliente da tk-note insieme: dei
    clienti legati alla stessa cartella resta quello col codice della cartella, poi quello con preventivi, poi il
    codice più piccolo (la stessa scelta su tutti i dispositivi); gli altri si tolgono, se non hanno preventivi."""
    gruppi = {}
    for c in archivio.clienti:
        if c.rifNote:
            gruppi.setdefault(c.rifNote, []).append(c)
    for rif, l in gruppi.items():
        if len(l) < 2:
            continue
        l.sort(key=lambda c: f"{0 if c.uid == rif else 1}{1 if not archivio.preventivi_di(c.id) else 0}{c.uid}")
        for c in l[1:]:
            archivio.elimina_cliente(c)


def trova_cliente_da_coppia(archivio, x):
    """Il cliente se c'è già (stesse regole di cliente_da_coppia), senza crearlo."""
    x = {k: x.get(k, "") for k in _CAMPI}
    nome, tel = _normale(x["nome"]), _cifre(x["telefono"])
    trovato = None
    if x["rif"]:
        trovato = next((c for c in archivio.clienti if c.uid == x["rif"]), None)
    if trovato is None and x["uid"]:
        trovato = next((c for c in archivio.clienti if c.rifNote == x["uid"]), None)
    if trovato is None and nome:
        trovato = next((c for c in archivio.clienti if _normale(c.nominativo) == nome
                        or _normale(f"{c.cognome} {c.nome}") == nome), None)
    if trovato is None and len(tel) >= 6:
        trovato = next((c for c in archivio.clienti if _cifre(c.telefono) == tel), None)
    return trovato


def rubrica(archivio, imp=None):
    """La rubrica di tk-clienti per il giro nello spazio Google: i clienti vanno in tk-note come cartelle, le
    cartelle dei clienti di tk-note diventano clienti qui (quelli cancellati qui non tornano). Con imp anche
    l'intestazione dell'attività, la stessa di tk-note (vince la più recente)."""
    def mia():
        return [json.loads(cliente_coppia(c)) for c in archivio.clienti if c.uid]

    def arriva(x, nuovo):
        if nuovo or trova_cliente_da_coppia(archivio, x) is not None:
            cliente_da_coppia(archivio, x)
    if imp is None:
        return mia, arriva

    def intestazione():
        return {**{k: str(v or "") for k, v in imp.intestazione.per_json().items()}, "agg": str(imp.agg_intestazione)}

    def nuova(i):
        from tkclienti.modelli import Intestazione
        try:
            agg = int(i.get("agg") or 0) or None
        except ValueError:
            agg = None
        imp.salva_intestazione(Intestazione.da_json(i), agg)
        imp.setValue("intestazione_arrivata", True)  # le Impostazioni mostrano quella arrivata
    return mia, arriva, intestazione, nuova


# ───────────────────────── verso tk-note ─────────────────────────

def consiglia_tk_note(ctx):
    from tkclienti.comuni import apri_url
    from tkclienti.grafica import conferma
    if conferma(ctx.finestra, T("Ti serve tk-note"),
                T("tk-note tiene una cartella per ogni cliente con note, PDF ed Excel, e i conti da incassare con gli "
                "acconti. Con tutti e due i programmi il preventivo va da solo nella cartella del cliente.\n\n"
                "Se ce l'hai già, aprila una volta: da lì in poi si trovano da sole. Se ce l'hai su un altro "
                "dispositivo, collega Google Drive con la stessa email in tutte e due."),
                si=T("Scaricala"), tipo="info"):
        apri_url(PAGINA_SOFTWARE)


def coppia_nuvola(ctx, drive=None):
    """La coppia con tk-note attraverso lo stesso spazio Google."""
    from tkclienti.sincro import Drive
    from tkclienti.util import data_dir
    return nuvola.CoppiaNuvola(drive or Drive(ctx.accesso), ctx.impostazioni, APP_NAME, ctx.impostazioni.dispositivo,
                               nuvola.nome_computer(), nuvola.piattaforma(), VERSION, os.path.join(data_dir(), "tmp"))


def _strada(ctx):
    """«qui» (tk-note su questo computer), «altrove» (su un altro dispositivo, via Google) o None."""
    if tk_coppia.installato(TK_NOTE):
        return "qui"
    if ctx.impostazioni.drive and nuvola.presenze(ctx.impostazioni):
        return "altrove"
    return None


def _manda(ctx, strada, dati, cosa, allegato=None):
    """Manda a tk-note per la strada giusta e dice com'è andata. cosa = come lo ricorda il riquadro «In coppia»."""
    if strada == "qui":
        try:
            ok = tk_coppia.manda(APP_NAME, TK_NOTE, dati, allegato)
        except OSError:
            ok = False
        if ok:
            nuvola.ricorda(ctx.impostazioni, "coppia_mandato", cosa)
            ctx.avvisa(T("Inviato a tk-note"))
        else:
            ctx.avvisa(T("Non sono riuscito ad aprire tk-note. Riprova."))
        return
    dove = nuvola.presenze(ctx.impostazioni)[0]
    nome_dove = dove["nome"] or T("un altro dispositivo")

    def lavoro():
        try:
            coppia_nuvola(ctx).manda(dati, allegato)
            return ""
        except Exception as e:  # noqa: BLE001
            ctx.scrivi_log(f"coppia via Google: {e!r}")
            from tkclienti.sincronia import frase_errore
            return frase_errore(T("Non sono riuscito a mandarlo a tk-note."), e)

    def fatto(errore):
        if errore:
            from tkclienti.grafica import avviso
            avviso(ctx.finestra, errore, T("Non mandato"), "errore")
            return
        nuvola.ricorda(ctx.impostazioni, "coppia_mandato", f"{cosa} → {nome_dove}")
        ctx.avvisa(T("Mandato a tk-note: lo trovi su {0}", nome_dove))
        ctx.aggiorna_impostazioni()
    ctx.lavoro(lavoro, fatto, T("Mando a tk-note"), T("Su {0}, attraverso Google Drive…", nome_dove))


def manda_pdf_a_tk_note(ctx, pdf, c):
    """Il PDF del preventivo nella cartella del cliente in tk-note (se c'è già, si aggiorna)."""
    strada = _strada(ctx)
    if strada is None:
        consiglia_tk_note(ctx)
        return
    percorso = pdf()
    if not percorso:
        return
    nome = os.path.basename(percorso)
    _manda(ctx, strada, {"cosa": "documento", "cliente": cliente_coppia(c), "nome": nome},
           T("PDF di {0}", c.nominativo), percorso)


def manda_conto_a_tk_note(ctx, p, c, pdf=None):
    """Il conto da incassare in tk-note con l'importo del preventivo (lì si segnano gli acconti) e il suo PDF."""
    strada = _strada(ctx)
    if strada is None:
        consiglia_tk_note(ctx)
        return
    # il PDF va insieme al conto: in tk-note arrivano tutti e due nella stessa cartella
    percorso = pdf() if pdf else None
    dati = {"cosa": "conto", "cliente": cliente_coppia(c), "titolo": T("Preventivo {0}", p.numero),
            "importo": str(round(p.totale * 100))}
    if percorso:
        dati["nome"] = os.path.basename(percorso)
    _manda(ctx, strada, dati, T("Conto del preventivo {0} di {1}", p.numero, c.nominativo), percorso or None)


def apri_in_tk_note(ctx, c):
    """Apre (o crea) la cartella del cliente in tk-note."""
    if c is None:
        return
    strada = _strada(ctx)
    if strada is None:
        consiglia_tk_note(ctx)
        return
    _manda(ctx, strada, {"cosa": "cliente", "cliente": cliente_coppia(c)}, T("Cartella di {0}", c.nominativo))


# ───────────────────────── da tk-note ─────────────────────────

def battito(chiuso=False):
    tk_coppia.battito(APP_NAME, VERSION, chiuso=chiuso)


def controlla_arrivi(ctx):
    """Le richieste arrivate da tk-note: «preventivo» apre il modulo nuovo per quel cliente, altrimenti la scheda."""
    arrivate = tk_coppia.ricevi(APP_NAME)
    for m in arrivate:
        try:
            cid = cliente_da_coppia(ctx.archivio, leggi_cliente_coppia(m.get("cliente")))
            c = next((x for x in ctx.archivio.clienti if x.id == cid), None)
            chi = c.nominativo if c else ""
            nuvola.ricorda(ctx.impostazioni, "coppia_ricevuto",
                           T("Preventivo per {0}", chi) if m.get("cosa") == "preventivo" else T("Cliente {0}", chi))
            if m.get("cosa") == "preventivo":
                ctx.nuovo_preventivo(cliente_id=cid)
            else:
                ctx.apri_cliente(cid)
        except Exception as e:  # noqa: BLE001
            ctx.scrivi_log(f"coppia: {e!r}")
            ctx.avvisa(T("Non sono riuscito ad aprire il cliente arrivato da tk-note."))
        finally:
            tk_coppia.finito(m)
    return bool(arrivate)


# ───────────────────────── da tk-note su un altro dispositivo ─────────────────────────

def arrivo_da_nuvola(archivio, memoria, m):
    """Gira nel thread della sincronizzazione: il cliente si prepara subito, il riquadro in Panoramica (e un avviso)
    dicono cosa è arrivato e lo aprono. Mai in silenzio, anche se qualcosa non va."""
    da = f"tk-note ({m['dispositivo']})" if m.get("dispositivo") else "tk-note"
    try:
        x = leggi_cliente_coppia(m.get("cliente"))
        cid = cliente_da_coppia(archivio, x)
        c = next((y for y in archivio.clienti if y.id == cid), None)
        chi = c.nominativo if c else x["nome"]
        cosa = "preventivo" if m.get("cosa") == "preventivo" else "cliente"
        testo = T("Da {0}: fai un preventivo a {1}", da, chi) if cosa == "preventivo" else T("Da {0}: il cliente {1}", da, chi)
        apri = {"cosa": cosa, "cliente": c.uid if c else ""}
    except Exception as e:  # noqa: BLE001
        from tkclienti.app import scrivi_log
        scrivi_log(f"coppia via Google: {e!r}")
        testo = T("Da {0} è arrivato un cliente che non sono riuscito a leggere: rimandalo da tk-note.", da)
        apri = {}
    nuvola.ricorda(memoria, "coppia_ricevuto", testo)
    memoria.setValue("coppia_arrivo", json.dumps({**apri, "testo": testo}, ensure_ascii=False))


def giro_nuvola(ctx, drive):
    """Dopo la sincronizzazione dei dati: presenza e messaggi da tk-note. Quanti messaggi sono arrivati."""
    return coppia_nuvola(ctx, drive).giro(lambda m: arrivo_da_nuvola(ctx.archivio, ctx.impostazioni, m),
                                          rubrica(ctx.archivio, ctx.impostazioni))


def arrivo(memoria):
    try:
        j = json.loads(memoria.value("coppia_arrivo", "") or "")
        return j if isinstance(j, dict) and j.get("testo") else None
    except (ValueError, TypeError):
        return None


def chiudi_arrivo(ctx):
    ctx.impostazioni.setValue("coppia_arrivo", "")
    ctx.aggiorna_tutto()


def apri_arrivo(ctx):
    a = arrivo(ctx.impostazioni) or {}
    c = next((x for x in ctx.archivio.clienti if x.uid == a.get("cliente")), None)
    chiudi_arrivo(ctx)
    if c is None:
        return
    if a.get("cosa") == "preventivo":
        ctx.nuovo_preventivo(cliente_id=c.id)
    else:
        ctx.apri_cliente(c.id)


def riquadro_arrivo(ctx):
    """In Panoramica: quello che è arrivato da tk-note su un altro dispositivo (None se niente)."""
    a = arrivo(ctx.impostazioni)
    if not a:
        return None
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget
    from tkclienti.grafica import NAVY, ic, pulsante
    from tkclienti import ACCENTO
    w = QWidget(objectName="arrivo")
    w.setAttribute(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#arrivo { background:rgba(37,99,235,.10); border-radius:14px; }")
    h = QHBoxLayout(w)
    h.setContentsMargins(16, 10, 10, 10)
    h.setSpacing(10)
    i = QLabel()
    i.setPixmap(ic("scarica", ACCENTO, 22).pixmap(22, 22))
    i.setStyleSheet("background:transparent;")
    h.addWidget(i)
    t = QLabel(a["testo"], wordWrap=True)
    t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700; background:transparent;")
    h.addWidget(t, 1)
    h.addWidget(pulsante(T("Apri"), lambda: apri_arrivo(ctx), "", "accento", "#ffffff"))
    h.addWidget(pulsante("", lambda: chiudi_arrivo(ctx), "chiudi", "", tip=T("Chiudi")))
    return w


def card_in_coppia(ctx):
    """Impostazioni: stato della coppia con tk-note, account, dove si trova, ultimi messaggi
    (la stessa card del telefono e dell'altro programma, con i nomi scambiati)."""
    from tkclienti.grafica import apri_url, card, descrizione, info_riga, pulsante, stato_coppia, titolo_card
    imp = ctx.impostazioni
    drive = imp.drive
    k, v = card()
    v.addLayout(titolo_card(T("In coppia con tk-note"), "scambia"))
    v.addWidget(descrizione(T("Il PDF del preventivo va nella cartella del cliente in tk-note e diventa un conto da incassare. I clienti creati in una compaiono da soli anche nell'altra, con Google Drive collegato alla stessa email.")))
    qui = tk_coppia.installato(TK_NOTE)
    altrove = nuvola.presenze(imp) if drive else []
    accoppiate = bool(qui or altrove)
    v.addWidget(stato_coppia(accoppiate))
    v.addWidget(info_riga(T("Account"), (imp.drive_account or "") if drive else T("Google Drive non collegato")))
    v.addWidget(info_riga(T("Su questo computer"), T("installata") if qui else T("non installata")))
    v.addWidget(info_riga(T("Altri dispositivi"), "—" if not drive else
                          (nuvola.descrivi_presenze(altrove) if altrove else T("nessuno con questo account"))))
    for chiave, etichetta in (("coppia_mandato", T("Ultimo mandato")), ("coppia_ricevuto", T("Ultimo ricevuto"))):
        r = nuvola.ricordo(imp, chiave)
        if r:
            v.addWidget(info_riga(etichetta, f"{r[0]}, {nuvola.data_ora_coppia(r[1])}"))
    v.addWidget(descrizione(T("Come si accoppiano: sullo stesso computer basta averli tutti e due; su dispositivi diversi "
                            "collega Google Drive con la stessa email in tk-note e in tk-clienti.")))
    if not accoppiate:
        v.addWidget(pulsante(T("Scaricala"), lambda: apri_url(PAGINA_SOFTWARE), "scarica", "accento", "#ffffff"))
    return k


# ───────────────────────── «Lo sapevi che…» ─────────────────────────

def sapevi_da_mostrare(ctx):
    """Se tk-note non c'è da nessuna parte, dopo 3 giorni d'uso (regola in tk_coppia_nuvola.py, uguale nelle app)."""
    imp = ctx.impostazioni
    altra_ce = tk_coppia.installato(TK_NOTE) or bool(imp.drive and nuvola.presenze(imp))
    return nuvola.sapevi_da_mostrare(imp, altra_ce)


def chiudi_sapevi(ctx, mai=False):
    nuvola.sapevi_chiuso(ctx.impostazioni, mai)
    ctx.aggiorna_tutto()


def scarica_dal_sapevi(ctx):
    from tkclienti.comuni import apri_url
    apri_url(PAGINA_SOFTWARE)
    chiudi_sapevi(ctx)


def riquadro_sapevi(ctx):
    """In Panoramica: «Lo sapevi che…» con «Scaricala» e «Non mostrarlo più» (None se non va mostrato)."""
    if not sapevi_da_mostrare(ctx):
        return None
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from tkclienti import ACCENTO
    from tkclienti.grafica import NAVY, ic, pulsante
    w = QWidget(objectName="sapevi")
    w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#sapevi { background:rgba(37,99,235,.10); border-radius:14px; }")
    v = QVBoxLayout(w)
    v.setContentsMargins(16, 10, 10, 12)
    v.setSpacing(8)
    h = QHBoxLayout()
    h.setSpacing(10)
    i = QLabel()
    i.setPixmap(ic("info", ACCENTO, 22).pixmap(22, 22))
    i.setStyleSheet("background:transparent;")
    h.addWidget(i, 0, Qt.AlignmentFlag.AlignTop)
    t = QLabel(T("Lo sapevi che tk-clienti lavora in coppia con tk-note? Il PDF del preventivo finisce da solo nella cartella del cliente e diventa un conto da incassare."), wordWrap=True)
    t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700; background:transparent;")
    h.addWidget(t, 1)
    h.addWidget(pulsante("", lambda: chiudi_sapevi(ctx), "chiudi", "", tip=T("Chiudi")), 0, Qt.AlignmentFlag.AlignTop)
    v.addLayout(h)
    b = QHBoxLayout()
    b.setContentsMargins(32, 0, 0, 0)
    b.addWidget(pulsante(T("Scaricala"), lambda: scarica_dal_sapevi(ctx), "", "accento", "#ffffff"))
    b.addWidget(pulsante(T("Non mostrarlo più"), lambda: chiudi_sapevi(ctx, True)))
    b.addStretch(1)
    v.addLayout(b)
    return w
