"""tk-clienti e tk-note in coppia sul computer (come sul telefono Android): il PDF del preventivo, il conto da
incassare e la cartella del cliente vanno in tk-note; da tk-note arriva la richiesta di fare un preventivo.
Se tk-note non c'è si consiglia di scaricarla. Il trasporto è in tk_coppia.py (uguale nei due programmi)."""
import json
import re

from tkclienti import APP_NAME, VERSION
from tkclienti import tk_coppia
from tkclienti.modelli import Cliente

TK_NOTE = "tk-note"
PAGINA_SOFTWARE = "https://pietrodefilippis.it/software/"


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


# ───────────────────────── il cliente tra le due app ─────────────────────────

def cliente_coppia(c):
    return json.dumps({"nome": c.nominativo, "telefono": c.telefono, "email": c.email,
                       "indirizzo": c.indirizzo_completo}, ensure_ascii=False)


def leggi_cliente_coppia(t):
    try:
        m = json.loads(t or "")
        return {k: str(m.get(k) or "").strip() for k in ("nome", "telefono", "email", "indirizzo")}
    except (ValueError, AttributeError):
        return {"nome": "", "telefono": "", "email": "", "indirizzo": ""}


def _normale(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def _cifre(s):
    """Le ultime 9 cifre: «+39 333 1234567» e «3331234567» sono lo stesso numero."""
    d = re.sub(r"\D", "", s or "")
    return d[-9:] if len(d) > 9 else d


def cliente_da_coppia(archivio, x):
    """Il cliente con lo stesso nome (nei due ordini) o lo stesso telefono, altrimenti uno nuovo. I contatti che
    mancano si completano, quelli già scritti non si toccano. Restituisce l'id."""
    nome, tel = _normale(x["nome"]), _cifre(x["telefono"])
    trovato = None
    if nome:
        trovato = next((c for c in archivio.clienti if _normale(c.nominativo) == nome
                        or _normale(f"{c.cognome} {c.nome}") == nome), None)
    if trovato is None and len(tel) >= 6:
        trovato = next((c for c in archivio.clienti if _cifre(c.telefono) == tel), None)
    if trovato is None:
        return archivio.salva_cliente(Cliente(nome=x["nome"] or "Cliente", telefono=x["telefono"], email=x["email"],
                                              indirizzo=x["indirizzo"]))
    cambiato = False
    if not trovato.telefono.strip() and x["telefono"]:
        trovato.telefono, cambiato = x["telefono"], True
    if not trovato.email.strip() and x["email"]:
        trovato.email, cambiato = x["email"], True
    if not trovato.indirizzo_completo and x["indirizzo"]:
        trovato.indirizzo, cambiato = x["indirizzo"], True
    return archivio.salva_cliente(trovato) if cambiato else trovato.id


# ───────────────────────── verso tk-note ─────────────────────────

def consiglia_tk_note(ctx):
    from tkclienti.comuni import apri_url
    from tkclienti.grafica import conferma
    if conferma(ctx.finestra, "Ti serve tk-note",
                "tk-note tiene una cartella per ogni cliente con note, PDF ed Excel, e i conti da incassare con gli "
                "acconti. Con tutti e due i programmi il preventivo va da solo nella cartella del cliente.\n\n"
                "Se ce l'hai già, aprila una volta: da lì in poi si trovano da sole.",
                si="Scaricala", tipo="info"):
        apri_url(PAGINA_SOFTWARE)


def _manda(ctx, dati, allegato=None):
    if not tk_coppia.installato(TK_NOTE):
        consiglia_tk_note(ctx)
        return
    try:
        ok = tk_coppia.manda(APP_NAME, TK_NOTE, dati, allegato)
    except OSError:
        ok = False
    if ok:
        ctx.avvisa("Inviato a tk-note")
    else:
        ctx.avvisa("Non sono riuscito ad aprire tk-note. Riprova.")


def manda_pdf_a_tk_note(ctx, pdf, c):
    """Il PDF del preventivo nella cartella del cliente in tk-note (se c'è già, si aggiorna)."""
    if not tk_coppia.installato(TK_NOTE):
        consiglia_tk_note(ctx)
        return
    percorso = pdf()
    if not percorso:
        return
    import os
    _manda(ctx, {"cosa": "documento", "cliente": cliente_coppia(c), "nome": os.path.basename(percorso)}, percorso)


def manda_conto_a_tk_note(ctx, p, c):
    """Il conto da incassare in tk-note con l'importo del preventivo: lì si segnano gli acconti."""
    _manda(ctx, {"cosa": "conto", "cliente": cliente_coppia(c), "titolo": f"Preventivo {p.numero}",
                 "importo": str(round(p.totale * 100))})


def apri_in_tk_note(ctx, c):
    """Apre (o crea) la cartella del cliente in tk-note."""
    if c is None:
        return
    _manda(ctx, {"cosa": "cliente", "cliente": cliente_coppia(c)})


# ───────────────────────── da tk-note ─────────────────────────

def battito(chiuso=False):
    tk_coppia.battito(APP_NAME, VERSION, chiuso=chiuso)


def controlla_arrivi(ctx):
    """Le richieste arrivate da tk-note: «preventivo» apre il modulo nuovo per quel cliente, altrimenti la scheda."""
    arrivate = tk_coppia.ricevi(APP_NAME)
    for m in arrivate:
        try:
            cid = cliente_da_coppia(ctx.archivio, leggi_cliente_coppia(m.get("cliente")))
            if m.get("cosa") == "preventivo":
                ctx.nuovo_preventivo(cliente_id=cid)
            else:
                ctx.apri_cliente(cid)
        except Exception as e:  # noqa: BLE001
            ctx.scrivi_log(f"coppia: {e!r}")
            ctx.avvisa("Non sono riuscito ad aprire il cliente arrivato da tk-note.")
        finally:
            tk_coppia.finito(m)
    return bool(arrivate)
