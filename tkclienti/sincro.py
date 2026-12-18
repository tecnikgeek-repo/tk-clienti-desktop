"""Sincronizzazione con Google Drive, uguale all'app per telefono (lib/dati/sincro_drive.dart e drive.dart) e allo
stesso motore di tk-note.

Ogni dispositivo scrive il SUO file («clienti-dati-<dispositivo>.json») con tutti i dati e legge quelli degli altri,
così due dispositivi non si cancellano a vicenda. Di ogni cosa vale l'ultima modifica (updatedAt), cosa per cosa.
Le cancellazioni restano fra gli «eliminati», così un altro dispositivo non le fa ricomparire. Clienti, preventivi e
movimenti si riconoscono dall'uid, gli articoli dal codice. Tutto nello spazio riservato alle app (appDataFolder) del
progetto Google comune con tk-note: si leggono e si cancellano SOLO i file «clienti-».

Accesso: client OAuth «Applicazione desktop» con PKCE e indirizzo di ritorno su 127.0.0.1 (il browser dell'utente),
il codice di aggiornamento (refresh token) nel portachiavi del sistema.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone

from tkclienti import VERSION
from tkclienti.archivio import chiave_articolo, segna_eliminato
from tkclienti.formati import adesso
from tkclienti.modelli import (BASE_IMPONIBILE, Articolo, Cliente, ConfigCommissione, Intestazione, Movimento,
                               Preventivo, RigaPreventivo)
from tkclienti.lingua import T

PERMESSO = "https://www.googleapis.com/auth/drive.appdata"
# in più, per la cartella scelta nel Drive: il permesso leggero vede solo i file e le cartelle create da tk-note e
# tk-clienti (stesso progetto Google), mai gli altri file dell'utente
PERMESSO_CARTELLA = "https://www.googleapis.com/auth/drive.file"
TIPO_CARTELLA = "application/vnd.google-apps.folder"
PREFISSO = "clienti-dati-"
_APP, _FORMATO = "tk-clienti", 1
_API = "https://www.googleapis.com/drive/v3/files"
_INVIO = "https://www.googleapis.com/upload/drive/v3/files"
_AGENTE = f"tk-clienti/{VERSION} (computer)"


def _credenziali_client():
    """ID e segreto del client desktop: entrano nel programma solo alla compilazione (tkclienti/_oauth.py, fuori dal
    repository) o dalla variabile TKCLIENTI_OAUTH nelle prove. Il segreto di un'app desktop non protegge niente da solo
    (Google lo sa): l'accesso lo dà l'utente nel suo browser."""
    try:
        from tkclienti import _oauth
        return _oauth.CLIENT_ID, _oauth.CLIENT_SECRET
    except ImportError:
        pass
    v = os.environ.get("TKCLIENTI_OAUTH", "")
    if v:
        try:
            j = json.load(open(v, encoding="utf-8")) if os.path.isfile(v) else json.loads(v)
            return j["client_id"], j["client_secret"]
        except Exception:
            pass
    return "", ""


def _contesto_ssl():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_SSL = _contesto_ssl()


# frasi dopo le quali nelle Impostazioni compare «Ricollega Google Drive»
RICOLLEGA = (T("Ricollega Google Drive dalle Impostazioni."),
             T("Ricollega Google Drive dalle Impostazioni: serve il permesso per la cartella scelta."))


class Frase(Exception):
    """Errore da mostrare così com'è all'utente (già scritto in italiano semplice)."""


class ErroreRete(Exception):
    """Internet assente o lento: si riprova più tardi."""


def _http(metodo, url, dati=None, intestazioni=None, tempo=60):
    req = urllib.request.Request(url, data=dati, method=metodo, headers={"User-Agent": _AGENTE, **(intestazioni or {})})
    try:
        with urllib.request.urlopen(req, timeout=tempo, context=_SSL) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, ssl.SSLError) as e:
        raise ErroreRete(str(e))


# ───────────────────────── accesso a Google ─────────────────────────

class AccessoGoogle:
    """Collegamento all'account Google: il refresh token sta nel portachiavi, la chiave del momento in memoria."""

    VOCE = "google-drive"

    def __init__(self, vault):
        self.vault = vault
        self._chiave = None
        self._scade = 0
        self._lock = threading.Lock()
        self.permessi = ""

    def collegato(self):
        try:
            return bool(self.vault.get_secret(self.VOCE))
        except Exception:
            return False

    def collega(self, apri_browser=webbrowser.open, annullato=lambda: False, attesa=300):
        """Apre il browser sulla pagina di Google e aspetta la risposta su 127.0.0.1. Ritorna l'email collegata.
        Lancia Frase se l'utente rifiuta o il tempo scade."""
        cid, segreto = _credenziali_client()
        if not cid:
            raise Frase(T("Questa versione di tk-clienti non può collegarsi a Google Drive."))
        verificatore = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
        sfida = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode()).digest()).rstrip(b"=").decode()
        stato = secrets.token_urlsafe(24)
        risposta = {}

        class Gestore(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if "code" not in q and "error" not in q:
                    self.send_response(404)
                    self.end_headers()
                    return
                risposta.update({k: v[0] for k, v in q.items()})
                ok = "code" in q and q.get("state", [""])[0] == stato
                testo = (T("Google Drive collegato a tk-clienti. Puoi chiudere questa scheda e tornare al programma.")
                         if ok else T("Collegamento annullato. Puoi chiudere questa scheda e tornare a tk-clienti."))
                pagina = (f"<!doctype html><meta charset='utf-8'><title>tk-clienti</title>"
                          f"<body style='font-family:Segoe UI,Arial,sans-serif;background:#0f172a;color:#fff;"
                          f"display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
                          f"<div style='background:#1e293b;padding:32px 40px;border-radius:20px;max-width:440px;"
                          f"text-align:center'><div style='color:#2057CE;font-weight:800;letter-spacing:2px;"
                          f"font-size:12px'>TK-CLIENTI</div><p style='font-size:17px;line-height:1.5'>{testo}</p>"
                          f"</div></body>").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(pagina)))
                self.end_headers()
                self.wfile.write(pagina)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Gestore)
        server.timeout = 0.5
        ritorno = f"http://127.0.0.1:{server.server_address[1]}"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": cid, "redirect_uri": ritorno, "response_type": "code",
            "scope": f"{PERMESSO} {PERMESSO_CARTELLA} openid email", "code_challenge": sfida, "code_challenge_method": "S256",
            "state": stato, "access_type": "offline", "prompt": "consent select_account"})
        try:
            if not apri_browser(url):
                raise Frase(T("Non riesco ad aprire il browser per collegare Google Drive."))
            fine = time.time() + attesa
            while not risposta and time.time() < fine and not annullato():
                server.handle_request()
        finally:
            server.server_close()
        if not risposta:
            raise Frase(T("Collegamento non completato: riprova."))
        if risposta.get("state") != stato or "code" not in risposta:
            raise Frase(T("Collegamento annullato."))
        stato_http, _, corpo = _http("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode({
            "code": risposta["code"], "client_id": cid, "client_secret": segreto, "redirect_uri": ritorno,
            "grant_type": "authorization_code", "code_verifier": verificatore}).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"})
        j = json.loads(corpo or b"{}")
        if stato_http != 200 or not j.get("refresh_token"):
            raise Frase(T("Google non ha dato l'accesso: riprova."))
        if PERMESSO not in j.get("scope", ""):
            raise Frase(T("Per sincronizzare serve il permesso su Google Drive: riprova e lascia la casella spuntata."))
        self.vault.set_secret(self.VOCE, j["refresh_token"])
        with self._lock:
            self._chiave, self._scade = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
            self.permessi = j.get("scope", "")
        return _email_da_id_token(j.get("id_token", ""))

    def scollega(self):
        tok = None
        try:
            tok = self.vault.get_secret(self.VOCE)
        except Exception:
            pass
        if tok:
            try:
                _http("POST", "https://oauth2.googleapis.com/revoke", urllib.parse.urlencode({"token": tok}).encode(),
                      {"Content-Type": "application/x-www-form-urlencoded"}, tempo=15)
            except Exception:
                pass
        try:
            self.vault.delete_secret(self.VOCE)
        except Exception:
            pass
        with self._lock:
            self._chiave, self._scade = None, 0

    def chiave(self, scaduta=None):
        """Chiave del momento, senza finestre. Lancia Frase se bisogna ricollegarsi."""
        with self._lock:
            if scaduta is not None and scaduta == self._chiave:
                self._chiave = None
            if self._chiave and time.time() < self._scade:
                return self._chiave
            try:
                tok = self.vault.get_secret(self.VOCE)
            except Exception:
                tok = None
            if not tok:
                raise Frase(RICOLLEGA[0])
            cid, segreto = _credenziali_client()
            stato, _, corpo = _http("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode({
                "refresh_token": tok, "client_id": cid, "client_secret": segreto,
                "grant_type": "refresh_token"}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            j = json.loads(corpo or b"{}")
            if stato in (400, 401) and j.get("error") in ("invalid_grant", "unauthorized_client", "invalid_client"):
                raise Frase(RICOLLEGA[0])
            if stato != 200:
                raise ErroreRete(f"token {stato}")
            self._chiave, self._scade = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
            self.permessi = j.get("scope", "")
            return self._chiave


def ha_permesso_cartella(accesso):
    """Se il collegamento ha già il permesso per le cartelle (i collegamenti fatti prima della 1.6.2/1.4.2 no)."""
    accesso.chiave()
    if not accesso.permessi:  # chiave presa prima di sapere i permessi: se ne prende una nuova
        accesso.chiave(scaduta=accesso._chiave)
    return PERMESSO_CARTELLA in accesso.permessi


def _email_da_id_token(t):
    try:
        corpo = t.split(".")[1]
        corpo += "=" * (-len(corpo) % 4)
        return json.loads(base64.urlsafe_b64decode(corpo)).get("email", "")
    except Exception:
        return ""


# ───────────────────────── Google Drive ─────────────────────────

class FileNuvola:
    def __init__(self, id, nome, cambiato):
        self.id, self.nome, self.cambiato = id, nome, cambiato


class Drive:
    """Lo spazio di tk-clienti su Google Drive (appDataFolder, comune con tk-note: si elencano solo i file «clienti-»)."""

    def __init__(self, accesso, cartella=None, per_cartelle=False):
        """cartella = id della cartella scelta per i dati (None = lo spazio nascosto delle app); per_cartelle =
        serve il permesso delle cartelle anche senza una cartella scelta (per sceglierla)."""
        self.accesso = accesso
        self.cartella = cartella or None
        self.per_cartelle = per_cartelle
        self._chiave = None

    def _manda(self, metodo, url, dati=None, intestazioni=None, tempo=300):
        """Una richiesta; se la chiave è scaduta ne prende un'altra e riprova una volta."""
        for volta in range(2):
            if self._chiave is None:
                self._chiave = self.accesso.chiave()
                if (self.cartella or self.per_cartelle) and not ha_permesso_cartella(self.accesso):
                    raise Frase(RICOLLEGA[1])
                self._chiave = self.accesso.chiave()
            stato, testa, corpo = _http(metodo, url, dati, {"Authorization": f"Bearer {self._chiave}",
                                                             **(intestazioni or {})}, tempo)
            if stato < 300:
                return testa, corpo
            if stato == 401 and volta == 0:
                self._chiave = self.accesso.chiave(scaduta=self._chiave)
                continue
            if b"storageQuotaExceeded" in (corpo or b""):
                raise Frase(T("Lo spazio su Google Drive è finito."))
            raise ErroreRete(f"Drive {stato}")

    def account(self):
        _, corpo = self._manda("GET", "https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)")
        return (json.loads(corpo).get("user") or {}).get("emailAddress", "")

    def elenco(self):
        out, pagina = [], None
        while True:
            q = {"spaces": "drive" if self.cartella else "appDataFolder", "pageSize": "1000",
                 "q": f"name contains '{PREFISSO}'" + (f" and '{self.cartella}' in parents and trashed = false"
                                                       if self.cartella else ""),
                 "fields": "nextPageToken,files(id,name,modifiedTime)"}
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            for f in j.get("files", []):
                out.append(FileNuvola(f["id"], f["name"], _data_drive(f["modifiedTime"])))
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def leggi_testo(self, f):
        _, corpo = self._manda("GET", f"{_API}/{f.id}?alt=media")
        return corpo.decode("utf-8")

    def scarica(self, f, dest):
        _, corpo = self._manda("GET", f"{_API}/{f.id}?alt=media")
        with open(dest, "wb") as fh:
            fh.write(corpo)

    def carica(self, nome, percorso, esistente=None, genitore=None):
        """I dati nella cartella scelta (o nello spazio delle app); la coppia passa genitore="appDataFolder"."""
        peso = os.path.getsize(percorso)
        url = f"{_INVIO}/{esistente.id}?uploadType=resumable" if esistente else f"{_INVIO}?uploadType=resumable"
        meta = {"name": nome}
        if esistente is None:
            meta["parents"] = [genitore or self.cartella or "appDataFolder"]
        testa, _ = self._manda("PATCH" if esistente else "POST", url, json.dumps(meta).encode(),
                               {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(peso)})
        dove = testa.get("Location") or testa.get("location")
        if not dove:
            raise ErroreRete("Drive: invio non iniziato")
        with open(percorso, "rb") as fh:
            self._manda("PUT", dove, fh.read(), {"Content-Length": str(peso)})

    def elimina(self, f):
        self._manda("DELETE", f"{_API}/{f.id}")

    # ── coppia con tk-note: presenze e messaggi (tk_coppia_nuvola.py) ──
    def elenco_coppia(self):
        out, pagina = [], None
        while True:
            q = {"spaces": "appDataFolder", "pageSize": "1000",
                 "q": "name contains 'presenza-' or name contains 'coppia-'",
                 "fields": "nextPageToken,files(id,name,modifiedTime)"}
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            out += [f for f in j.get("files", []) if f["name"].startswith(("presenza-", "coppia-"))]
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def leggi_coppia(self, f):
        return self._manda("GET", f"{_API}/{f['id']}?alt=media")[1]

    def carica_coppia(self, nome, dati, esistente=None):
        import tempfile
        fd, t = tempfile.mkstemp(prefix="tkc-invio-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(dati)
            self.carica(nome, t, FileNuvola(esistente["id"], nome, None) if esistente else None, "appDataFolder")
        finally:
            try:
                os.remove(t)
            except OSError:
                pass

    def elimina_coppia(self, f):
        try:
            self._manda("DELETE", f"{_API}/{f['id']}")
            return True
        except ErroreRete as e:
            if str(e).endswith("404"):
                return False
            raise

    # ── la cartella dei dati nel Drive dell'utente (come drive.dart delle app) ──
    def cartelle(self):
        """Le cartelle create da tk-note e tk-clienti (col permesso leggero si vedono solo quelle): [(id, nome)]."""
        out, pagina = [], None
        while True:
            q = {"spaces": "drive", "pageSize": "1000", "orderBy": "name",
                 "q": f"mimeType = '{TIPO_CARTELLA}' and trashed = false", "fields": "nextPageToken,files(id,name)"}
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            out += [(f["id"], f["name"]) for f in j.get("files", [])]
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def crea_cartella(self, nome):
        """Una cartella nuova in «Il mio Drive»: (id, nome)."""
        _, corpo = self._manda("POST", _API + "?fields=id,name",
                               json.dumps({"name": nome, "mimeType": TIPO_CARTELLA}).encode(),
                               {"Content-Type": "application/json; charset=UTF-8"})
        j = json.loads(corpo)
        return j["id"], j["name"]

    def leggi_scelta(self, app):
        """La cartella scelta per app (coppia-cartella-<app>.json nello spazio delle app, la leggono tutti i suoi
        dispositivi, telefoni e computer): (id, nome) oppure None."""
        f = next((f for f in self.elenco_coppia() if f["name"] == f"coppia-cartella-{app}.json"), None)
        if f is None:
            return None
        try:
            j = json.loads(self.leggi_coppia(f).decode("utf-8"))
            return str(j.get("id") or ""), str(j.get("nome") or "")
        except (ValueError, AttributeError):
            return None

    def scrivi_scelta(self, app, cid, nome):
        f = next((f for f in self.elenco_coppia() if f["name"] == f"coppia-cartella-{app}.json"), None)
        self.carica_coppia(f"coppia-cartella-{app}.json", json.dumps(
            {"formato": 1, "id": cid, "nome": nome, "quando": int(time.time() * 1000)}, ensure_ascii=False).encode("utf-8"), f)


def _data_drive(t):
    t = t.replace("Z", "+00:00")
    t = re.sub(r"\.(\d{1,6})\d*", lambda m: "." + m.group(1).ljust(6, "0"), t)
    return datetime.fromisoformat(t)


# ───────────────────────── sincronizzatore ─────────────────────────

def _n(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _senza(r, via):
    return {k: v for k, v in r.items() if k not in via}


class SincroClienti:
    """Port fedele di SincroClienti (sincro_drive.dart): stesse regole, stesso risultato su telefono e computer.
    [mem] = impostazioni: intestazione, commissione, agg_intestazione, agg_commissione, salva_intestazione(i, agg),
    salva_commissione(c, agg), drive_letti, drive_impronta, salva_drive_letti(letti, impronta), campi_listino,
    colonne_listino, agg_listino, salva_listino_da_altri(campi, colonne, agg)."""

    def __init__(self, archivio, mem, nuvola, dispositivo, temp):
        self.a, self.mem, self.nuvola = archivio, mem, nuvola
        self.dispositivo, self.temp = dispositivo, temp
        self.altri = 0
        self.ultimo_altri = None

    @property
    def mio_file(self):
        return f"{PREFISSO}{self.dispositivo}.json"

    def stato(self):
        """Tutti i dati di questo dispositivo, sempre nello stesso ordine (stesso contenuto = stesso file)."""
        q = self.a._query
        clienti = q("SELECT * FROM clienti ORDER BY uid")
        uid_cliente = {r["id"]: r["uid"] for r in clienti}
        articoli = q("SELECT * FROM articoli ORDER BY codice")
        codice_art = {r["id"]: r["codice"] for r in articoli}
        righe = {}
        for r in q("SELECT * FROM righe_preventivo ORDER BY preventivoId, ordine"):
            righe.setdefault(r["preventivoId"], []).append(
                {**_senza(r, ("id", "preventivoId", "articoloId")), "articolo": codice_art.get(r["articoloId"])})
        m = self.mem
        listino = {}
        if m.agg_listino > 0:  # solo da quando qualcuno l'ha toccata: il file resta quello di prima
            listino = {"listino": {"campi": list(m.campi_listino), "colonne": list(m.colonne_listino),
                                   "agg": m.agg_listino}}
        return {
            "app": _APP,
            "formato": _FORMATO,
            "clienti": [_senza(r, ("id",)) for r in clienti],
            # «campi» (le colonne in più del listino) solo se ci sono: il file resta quello di prima per chi non le ha
            "articoli": [_senza(r, ("id",) if r.get("campi") else ("id", "campi")) for r in articoli],
            "preventivi": [{**_senza(r, ("id", "clienteId")), "cliente": uid_cliente.get(r["clienteId"]),
                            "righe": righe.get(r["id"], [])} for r in q("SELECT * FROM preventivi ORDER BY uid")],
            "movimenti": [{**_senza(r, ("id", "articoloId")), "articolo": codice_art.get(r["articoloId"])}
                          for r in q("SELECT * FROM movimenti_magazzino ORDER BY uid")],
            "intestazione": {**m.intestazione.per_json(), "agg": m.agg_intestazione},
            "commissione": {"percentuale": m.commissione.percentuale_default, "base": m.commissione.base_calcolo,
                            "agg": m.agg_commissione},
            **listino,
            "eliminati": dict(sorted(self.a.eliminati.items())),
        }

    def esegui(self):
        files = self.nuvola.elenco()
        degli_altri = [f for f in files if f.nome.startswith(PREFISSO) and f.nome != self.mio_file]
        self.altri = len(degli_altri)
        self.ultimo_altri = max((f.cambiato for f in degli_altri), default=None)
        letti = self.mem.drive_letti
        stati = []
        for f in degli_altri:
            if letti.get(f.nome) == _ms(f.cambiato):
                continue  # già unito così com'è: non serve rileggerlo
            m = json.loads(self.nuvola.leggi_testo(f))
            # una versione futura dell'app: non la capisco, quindi non tocco niente
            if m.get("app") != _APP or m.get("formato") != _FORMATO:
                raise Frase(T("Aggiorna tk-clienti: un altro dispositivo ha una versione più nuova."))
            stati.append(m)
        for m in stati:
            self.unisci(m)
        if stati:
            self.a.ricarica()
        testo = json.dumps(self.stato(), ensure_ascii=False, separators=(",", ":"))
        impronta = hashlib.sha256(testo.encode("utf-8")).hexdigest()
        esistente = next((f for f in files if f.nome == self.mio_file), None)
        if esistente is None or impronta != self.mem.drive_impronta:
            mio = os.path.join(self.temp, self.mio_file)
            with open(mio, "w", encoding="utf-8") as fh:
                fh.write(testo)
            try:
                self.nuvola.carica(self.mio_file, mio, esistente=esistente)
            finally:
                os.remove(mio)
        self.mem.salva_drive_letti({f.nome: _ms(f.cambiato) for f in degli_altri}, impronta)

    def svuota(self):
        """Elimina quello che tk-clienti tiene online (solo i suoi file: lo spazio è comune con tk-note)."""
        for f in self.nuvola.elenco():
            if f.nome.startswith(PREFISSO):
                self.nuvola.elimina(f)
        self.mem.salva_drive_letti({}, "")

    # ── unione ──
    def unisci(self, m):
        """Unisce i dati di un altro dispositivo in quelli di questo (in una transazione: o tutto o niente)."""
        tolti = {str(k): _n(v) for k, v in (m.get("eliminati") or {}).items()}
        rem_clienti = m.get("clienti") or []
        rem_articoli = m.get("articoli") or []
        rem_prev = m.get("preventivi") or []
        rem_mov = m.get("movimenti") or []
        ins = self.a._inserisci
        agg_riga = self.a._aggiorna

        def lavoro(db):
            def tutte(sql, args=()):
                return [dict(r) for r in db.execute(sql, args).fetchall()]

            elim = {r["uid"]: _n(r["quando"]) for r in tutte("SELECT uid, quando FROM eliminati")}

            def segna(uid, quando):
                segna_eliminato(db, uid, quando)
                if elim.get(uid, -1) < quando:
                    elim[uid] = quando

            def morto(uid, agg):
                return elim.get(uid, -1) >= agg

            # 1. cancellazioni dell'altro: prima preventivi e articoli, poi i clienti (che i preventivi tengono in vita)
            prev_loc = {r["uid"]: r for r in tutte("SELECT id, uid, updatedAt FROM preventivi")}
            art_loc = {r["codice"]: r for r in tutte("SELECT id, codice, updatedAt FROM articoli")}
            cli_loc = {r["uid"]: r for r in tutte("SELECT id, uid, updatedAt FROM clienti")}
            for uid, quando in tolti.items():
                if uid.startswith("art:"):
                    r = art_loc.get(uid[4:])
                    if r is not None and _n(r["updatedAt"]) <= quando:
                        db.execute("DELETE FROM articoli WHERE id = ?", (r["id"],))  # i movimenti vanno via con lui
                        art_loc.pop(uid[4:], None)
                else:
                    r = prev_loc.get(uid)
                    if r is not None and _n(r["updatedAt"]) <= quando:
                        db.execute("DELETE FROM preventivi WHERE id = ?", (r["id"],))  # le righe vanno via con lui
                        prev_loc.pop(uid, None)
                if uid not in cli_loc:
                    segna(uid, quando)
            # un cliente con dei preventivi vivi (qui o di là) non si cancella: i preventivi resterebbero orfani
            servono = {r["uid"] for r in tutte(
                "SELECT DISTINCT c.uid FROM preventivi p JOIN clienti c ON c.id = p.clienteId")}
            servono |= {str(r.get("cliente")) for r in rem_prev if not morto(str(r.get("uid")), _n(r.get("updatedAt")))}
            for uid, quando in tolti.items():
                r = cli_loc.get(uid)
                if r is None or uid in servono:
                    continue
                if _n(r["updatedAt"]) <= quando:
                    db.execute("DELETE FROM clienti WHERE id = ?", (r["id"],))
                    cli_loc.pop(uid, None)
                segna(uid, quando)

            # 2. clienti
            for r in rem_clienti:
                uid, agg = str(r.get("uid") or ""), _n(r.get("updatedAt"))
                if not uid:
                    continue
                if morto(uid, agg):
                    if uid not in servono:
                        continue
                    # torna in vita perché un preventivo vivo ne ha bisogno
                    db.execute("DELETE FROM eliminati WHERE uid = ?", (uid,))
                    elim.pop(uid, None)
                loc = cli_loc.get(uid)
                if loc is not None and _n(loc["updatedAt"]) >= agg:
                    continue
                c = Cliente.da_riga(r)
                if loc is not None:
                    agg_riga(db, "clienti", c.per_db(con_id=False), loc["id"])
                else:
                    cli_loc[uid] = {"id": ins(db, "clienti", c.per_db(con_id=False)), "uid": uid, "updatedAt": agg}

            # 3. articoli (si riconoscono dal codice)
            for r in rem_articoli:
                codice, agg = str(r.get("codice") or ""), _n(r.get("updatedAt"))
                if not codice or morto(chiave_articolo(codice), agg):
                    continue
                loc = art_loc.get(codice)
                if loc is not None and _n(loc["updatedAt"]) >= agg:
                    continue
                x = Articolo.da_riga(r)
                if loc is not None:
                    agg_riga(db, "articoli", x.per_db(con_id=False), loc["id"])
                else:
                    art_loc[codice] = {"id": ins(db, "articoli", x.per_db(con_id=False)), "codice": codice,
                                       "updatedAt": agg}

            # 4. preventivi con le loro righe
            for r in rem_prev:
                uid, agg = str(r.get("uid") or ""), _n(r.get("updatedAt"))
                if not uid or morto(uid, agg):
                    continue
                loc = prev_loc.get(uid)
                if loc is not None and _n(loc["updatedAt"]) >= agg:
                    continue
                cliente = cli_loc.get(str(r.get("cliente")))
                if cliente is None:
                    continue  # il cliente non è arrivato: alla prossima
                x = Preventivo.da_riga({**r, "clienteId": cliente["id"]})
                # stesso numero, preventivi diversi (fatti su due dispositivi senza Internet): il numero resta a chi
                # ha l'uid più piccolo, l'altro prende il primo libero. Lo stesso su tutti i dispositivi.
                doppio = tutte("SELECT id, uid FROM preventivi WHERE numero = ? AND uid != ?", (x.numero, uid))
                if doppio:
                    ora = adesso()
                    if uid < str(doppio[0]["uid"]):
                        db.execute("UPDATE preventivi SET numero = ?, updatedAt = ? WHERE id = ?",
                                   (_numero_libero(db, x.numero), ora, doppio[0]["id"]))
                    else:
                        x.numero = _numero_libero(db, x.numero)
                        x.updatedAt = agg = ora
                if loc is not None:
                    id_ = loc["id"]
                    agg_riga(db, "preventivi", x.per_db(con_id=False), id_)
                    db.execute("DELETE FROM righe_preventivo WHERE preventivoId = ?", (id_,))
                else:
                    id_ = ins(db, "preventivi", x.per_db(con_id=False))
                prev_loc[uid] = {"id": id_, "uid": uid, "updatedAt": agg}
                for ordine, riga in enumerate(r.get("righe") or []):
                    art = art_loc.get(str(riga.get("articolo")))
                    ins(db, "righe_preventivo", RigaPreventivo.da_riga(
                        {**riga, "preventivoId": id_, "ordine": ordine,
                         "articoloId": art["id"] if art else None}).per_db(con_id=False))

            # 5. movimenti di magazzino (non cambiano mai: si aggiungono quelli che mancano)
            mov_loc = {r["uid"] for r in tutte("SELECT uid FROM movimenti_magazzino")}
            for r in rem_mov:
                uid = str(r.get("uid") or "")
                if not uid or uid in mov_loc:
                    continue
                art = art_loc.get(str(r.get("articolo")))
                if art is None:
                    continue
                ins(db, "movimenti_magazzino", Movimento.da_riga({**r, "articoloId": art["id"]}).per_db(con_id=False))
                mov_loc.add(uid)

        self.a._transazione(lavoro)

        # 6. intestazione del PDF, commissione e dati degli articoli: vale l'ultima modifica
        it = m.get("intestazione")
        if isinstance(it, dict) and _n(it.get("agg")) > self.mem.agg_intestazione:
            self.mem.salva_intestazione(Intestazione.da_json(it), agg=_n(it.get("agg")))
        co = m.get("commissione")
        if isinstance(co, dict) and _n(co.get("agg")) > self.mem.agg_commissione:
            perc = co.get("percentuale")
            self.mem.salva_commissione(ConfigCommissione(
                float(perc) if isinstance(perc, (int, float)) else 0.0, str(co.get("base") or BASE_IMPONIBILE)),
                agg=_n(co.get("agg")))
        li = m.get("listino")
        if isinstance(li, dict) and _n(li.get("agg")) > self.mem.agg_listino:
            def lista(v):
                return [str(x) for x in v] if isinstance(v, list) else []
            self.mem.salva_listino_da_altri(lista(li.get("campi")), lista(li.get("colonne")), _n(li.get("agg")))


def _ms(d):
    return int(d.timestamp() * 1000)


def _numero_libero(db, numero):
    """Primo numero libero dello stesso anno («2026-007» → «2026-012»); per i numeri scritti a mano «X-2», «X-3»…"""
    usati = {str(r[0]) for r in db.execute("SELECT numero FROM preventivi").fetchall()}
    m = re.fullmatch(r"(\d{4})-(\d+)", numero)
    if m:
        massimo = 0
        for u in usati:
            x = re.fullmatch(rf"{m[1]}-(\d+)", u)
            if x:
                massimo = max(massimo, int(x[1]))
        return f"{m[1]}-{massimo + 1:03d}"
    i = 2
    while f"{numero}-{i}" in usati:
        i += 1
    return f"{numero}-{i}"
