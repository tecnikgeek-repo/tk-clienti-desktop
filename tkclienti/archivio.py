"""Archivio di tk-clienti (archivio.dart + database.dart): stesso database dell'app per telefono (tk_clienti.db,
schema 4: uid per clienti, preventivi e movimenti e tabella «eliminati», per la sincronizzazione con Google Drive), clienti e preventivi in memoria (sono pochi), articoli letti a pagine (il listino può avere migliaia
di righe). Gli import non rompono i vincoli tra le tabelle."""
import sqlite3
import threading
from datetime import datetime

from tkclienti.formati import adesso, nuovo_uid
from tkclienti.modelli import (ORIGINE_LISTINO, PREFISSO_LISTINO, Articolo, Cliente, Movimento, Preventivo, RigaPreventivo)
from tkclienti.lingua import T

NOME_DATABASE = "tk_clienti.db"
VERSIONE_DATABASE = 7

LISTINO, CLIENTI, PREVENTIVI = "listino", "clienti", "preventivi"
DOMINI = (LISTINO, CLIENTI, PREVENTIVI)

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS clienti (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, nome TEXT NOT NULL, "
    "cognome TEXT NOT NULL, telefono TEXT NOT NULL, email TEXT NOT NULL, piva TEXT NOT NULL, "
    "codiceFiscale TEXT NOT NULL, codiceSdi TEXT NOT NULL, pec TEXT NOT NULL, indirizzo TEXT NOT NULL, "
    "cap TEXT NOT NULL, citta TEXT NOT NULL, provincia TEXT NOT NULL, note TEXT NOT NULL, tag TEXT NOT NULL, "
    "commissionePerc REAL NOT NULL, createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS articoli (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, codice TEXT NOT NULL, "
    "descrizione TEXT NOT NULL, prezzoListino REAL NOT NULL, prezzoRivenditore REAL NOT NULL, pagina INTEGER, "
    "ean13 TEXT NOT NULL, giacenza REAL NOT NULL, unitaMisura TEXT NOT NULL, categoria TEXT NOT NULL, "
    "note TEXT NOT NULL, origine TEXT NOT NULL, createdAt INTEGER NOT NULL, updatedAt INTEGER NOT NULL)",
    "CREATE UNIQUE INDEX IF NOT EXISTS index_articoli_codice ON articoli (codice)",
    "CREATE TABLE IF NOT EXISTS preventivi (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, numero TEXT NOT NULL, "
    "clienteId INTEGER NOT NULL, data INTEGER NOT NULL, validita INTEGER NOT NULL, ivaPercentuale REAL NOT NULL, "
    "scontoGlobale REAL NOT NULL, totaleImponibile REAL NOT NULL, totaleIva REAL NOT NULL, totale REAL NOT NULL, "
    "note TEXT NOT NULL, stato TEXT NOT NULL, commissionePerc REAL NOT NULL, createdAt INTEGER NOT NULL, "
    "updatedAt INTEGER NOT NULL, "
    "FOREIGN KEY(clienteId) REFERENCES clienti(id) ON UPDATE NO ACTION ON DELETE RESTRICT )",
    "CREATE INDEX IF NOT EXISTS index_preventivi_clienteId ON preventivi (clienteId)",
    "CREATE UNIQUE INDEX IF NOT EXISTS index_preventivi_numero ON preventivi (numero)",
    "CREATE TABLE IF NOT EXISTS righe_preventivo (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, "
    "preventivoId INTEGER NOT NULL, ordine INTEGER NOT NULL, codice TEXT NOT NULL, descrizione TEXT NOT NULL, "
    "quantita REAL NOT NULL, unitaMisura TEXT NOT NULL, prezzoUnitario REAL NOT NULL, "
    "scontoPercentuale REAL NOT NULL, articoloId INTEGER, "
    "FOREIGN KEY(preventivoId) REFERENCES preventivi(id) ON UPDATE NO ACTION ON DELETE CASCADE )",
    "CREATE INDEX IF NOT EXISTS index_righe_preventivo_preventivoId ON righe_preventivo (preventivoId)",
    "CREATE TABLE IF NOT EXISTS movimenti_magazzino (id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, "
    "articoloId INTEGER NOT NULL, tipo TEXT NOT NULL, quantita REAL NOT NULL, giacenzaPrecedente REAL NOT NULL, "
    "giacenzaNuova REAL NOT NULL, causale TEXT NOT NULL, riferimento TEXT NOT NULL, data INTEGER NOT NULL, "
    "FOREIGN KEY(articoloId) REFERENCES articoli(id) ON UPDATE NO ACTION ON DELETE CASCADE )",
    "CREATE INDEX IF NOT EXISTS index_movimenti_magazzino_articoloId ON movimenti_magazzino (articoloId)",
    "CREATE INDEX IF NOT EXISTS index_movimenti_magazzino_data ON movimenti_magazzino (data)",
]

# schema 4: codice unico (gli articoli si riconoscono già dal codice) e cancellazioni
SCHEMA_4 = [
    "ALTER TABLE clienti ADD COLUMN uid TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE preventivi ADD COLUMN uid TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE movimenti_magazzino ADD COLUMN uid TEXT NOT NULL DEFAULT ''",
    "CREATE TABLE IF NOT EXISTS eliminati (uid TEXT PRIMARY KEY NOT NULL, quando INTEGER NOT NULL)",
]

# schema 5 (coppia con tk-note): il legame del cliente con la sua cartella in tk-note
SCHEMA_5 = ["ALTER TABLE clienti ADD COLUMN rifNote TEXT NOT NULL DEFAULT ''"]
# schema 6: gli altri dati del cliente (Vettura, Targa, Km…) in righe «Nome: valore», come in tk-note
SCHEMA_6 = ["ALTER TABLE clienti ADD COLUMN campi TEXT NOT NULL DEFAULT ''"]
# schema 7: «campi» anche negli articoli: le altre colonne del listino (Marca, Modello…)
SCHEMA_7 = ["ALTER TABLE articoli ADD COLUMN campi TEXT NOT NULL DEFAULT ''"]


def assegna_uid(db):
    """Dà un uid a chi non ce l'ha (dopo la migrazione e, per sicurezza, a ogni apertura)."""
    for t in ("clienti", "preventivi", "movimenti_magazzino"):
        db.execute(f"UPDATE {t} SET uid = lower(hex(randomblob(16))) WHERE uid = ''")


def chiave_articolo(codice):
    """Chiave di un articolo fra gli eliminati: gli articoli si riconoscono dal codice, su tutti i dispositivi."""
    return f"art:{codice}"


def segna_eliminato(db, uid, quando=None):
    """Segna una cancellazione (la più recente vince)."""
    if not uid:
        return
    db.execute("INSERT OR REPLACE INTO eliminati (uid, quando) "
               "VALUES (?1, MAX(?2, COALESCE((SELECT quando FROM eliminati WHERE uid = ?1), 0)))",
               (uid, quando if quando is not None else adesso()))


class Avviso(Exception):
    """Errore con una frase da mostrare così com'è (come i `throw '...'` dell'app)."""


def apri_database(percorso):
    db = sqlite3.connect(percorso, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    # come Room: le cascate (preventivo → righe, articolo → movimenti) e il blocco sul cliente le fa SQLite
    db.execute("PRAGMA foreign_keys = ON")
    versione = db.execute("PRAGMA user_version").fetchone()[0]
    if versione == 0:
        for s in SCHEMA + SCHEMA_4 + SCHEMA_5 + SCHEMA_6 + SCHEMA_7:
            db.execute(s)
    else:
        if versione < 2:
            db.execute("ALTER TABLE articoli ADD COLUMN origine TEXT NOT NULL DEFAULT 'listino'")
        if versione < 3:
            db.execute("ALTER TABLE clienti ADD COLUMN commissionePerc REAL NOT NULL DEFAULT -1")
            db.execute("ALTER TABLE preventivi ADD COLUMN commissionePerc REAL NOT NULL DEFAULT -1")
        if versione < 4:
            for s in SCHEMA:  # tutte «IF NOT EXISTS»: crea solo le tabelle che mancassero
                db.execute(s)
            for s in SCHEMA_4:
                db.execute(s)
        if versione < 5:
            for s in SCHEMA_5:
                db.execute(s)
        if versione < 6:
            for s in SCHEMA_6:
                db.execute(s)
        # la colonna potrebbe esserci già (database rimesso a una versione vecchia): si aggiunge solo se manca
        if versione < 7 and not any(c[1] == "campi" for c in db.execute("PRAGMA table_info(articoli)")):
            for s in SCHEMA_7:
                db.execute(s)
    db.execute(f"PRAGMA user_version = {VERSIONE_DATABASE}")
    assegna_uid(db)
    return db


def _riga(r):
    return dict(r) if r is not None else None


class Archivio:
    def __init__(self, db):
        self.db = db
        self.blocco = threading.RLock()
        self.clienti = []
        self.preventivi = []
        self.n_articoli = 0
        self.giro = 0  # versione dei dati: cambia a ogni modifica
        self.eliminati = {}  # cancellazioni da ricordare: uid (articoli: «art:» + codice) → momento
        self.on_modifica = None  # f(dominio): programma il salvataggio del file collegato
        self._ascoltatori = []

    # ── avvisi alle schermate ──
    def ascolta(self, f):
        self._ascoltatori.append(f)

    def _avvisa(self):
        for f in list(self._ascoltatori):
            try:
                f()
            except Exception:  # noqa: BLE001
                pass

    def _modificato(self, domini):
        for d in domini:
            if self.on_modifica:
                self.on_modifica(d)

    def _query(self, sql, args=()):
        with self.blocco:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _transazione(self, f):
        with self.blocco:
            self.db.execute("BEGIN")
            try:
                r = f(self.db)
                self.db.execute("COMMIT")
                return r
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    @staticmethod
    def _inserisci(db, tabella, m, sostituisci=False, ignora=False):
        colonne = ", ".join(m.keys())
        segni = ", ".join("?" for _ in m)
        verbo = "INSERT OR REPLACE" if sostituisci else ("INSERT OR IGNORE" if ignora else "INSERT")
        return db.execute(f"INSERT{verbo[6:]} INTO {tabella} ({colonne}) VALUES ({segni})", list(m.values())).lastrowid

    @staticmethod
    def _aggiorna(db, tabella, m, id_):
        imposta = ", ".join(f"{k} = ?" for k in m)
        db.execute(f"UPDATE {tabella} SET {imposta} WHERE id = ?", list(m.values()) + [id_])

    # ───────────────────────── lettura ─────────────────────────
    def ricarica(self):
        with self.blocco:
            self.clienti = sorted((Cliente.da_riga(r) for r in self._query("SELECT * FROM clienti")),
                                  key=lambda c: (c.cognome.lower(), c.nome.lower()))
            self.preventivi = sorted((Preventivo.da_riga(r) for r in self._query("SELECT * FROM preventivi")),
                                     key=lambda p: -p.data)
            self.n_articoli = self.db.execute("SELECT COUNT(*) FROM articoli").fetchone()[0]
            self.eliminati = {r["uid"]: int(r["quando"]) for r in self._query("SELECT uid, quando FROM eliminati")}
            self.giro += 1
        self._avvisa()

    def cliente(self, id_):
        for c in self.clienti:
            if c.id == id_:
                return c
        return None

    def cerca_clienti(self, q):
        """Nome e cognome (nei due ordini), telefono, email, P.IVA, città."""
        t = (q or "").strip().lower()
        if not t:
            return list(self.clienti)
        return [c for c in self.clienti
                if t in f"{c.nome} {c.cognome}".lower() or t in f"{c.cognome} {c.nome}".lower()
                or t in c.telefono or t in c.email.lower() or t in c.piva.lower() or t in c.citta.lower()]

    def preventivi_di(self, cliente_id):
        return [p for p in self.preventivi if p.clienteId == cliente_id]

    def nome_cliente(self, id_):
        c = self.cliente(id_)
        if c is None:
            return T("Cliente eliminato")
        return c.nominativo or T("(senza nome)")

    # ───────────────────────── clienti ─────────────────────────
    def salva_cliente(self, c):
        ora = adesso()
        with self.blocco:
            if c.id == 0:
                c.createdAt = c.updatedAt = ora
                if not c.uid:
                    c.uid = nuovo_uid()
                c.id = self._inserisci(self.db, "clienti", c.per_db(con_id=False))
            else:
                c.updatedAt = ora
                self._aggiorna(self.db, "clienti", c.per_db(con_id=False), c.id)
        self.ricarica()
        self._modificato([CLIENTI])
        return c.id

    def elimina_cliente(self, c):
        """False se ha preventivi (il database lo impedisce, come nell'app)."""
        if self.preventivi_di(c.id):
            return False

        def lavoro(db):
            db.execute("DELETE FROM clienti WHERE id = ?", (c.id,))
            segna_eliminato(db, c.uid)
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([CLIENTI])
        return True

    # ───────────────────────── articoli ─────────────────────────
    def cerca_articoli(self, q, limite=150):
        """Codice, descrizione, EAN: prima il codice uguale, poi quelli che iniziano così."""
        t = (q or "").strip()
        if not t:
            righe = self._query("SELECT * FROM articoli ORDER BY codice COLLATE NOCASE LIMIT ?", (limite,))
        else:
            righe = self._query(
                "SELECT * FROM articoli WHERE LOWER(codice) LIKE '%' || LOWER(?1) || '%' "
                "OR LOWER(descrizione) LIKE '%' || LOWER(?1) || '%' OR ean13 LIKE '%' || ?1 || '%' "
                "ORDER BY CASE WHEN LOWER(codice) = LOWER(?1) THEN 0 WHEN LOWER(codice) LIKE LOWER(?1) || '%' THEN 1 "
                "ELSE 2 END, codice COLLATE NOCASE LIMIT ?2", (t, limite))
        return [Articolo.da_riga(r) for r in righe]

    def articolo(self, id_):
        r = self._query("SELECT * FROM articoli WHERE id = ?", (id_,))
        return Articolo.da_riga(r[0]) if r else None

    def articolo_per_codice(self, codice):
        r = self._query("SELECT * FROM articoli WHERE codice = ? LIMIT 1", (codice.strip(),))
        return Articolo.da_riga(r[0]) if r else None

    def tutti_articoli(self):
        return [Articolo.da_riga(r) for r in self._query("SELECT * FROM articoli ORDER BY codice COLLATE NOCASE")]

    def salva_articolo(self, a):
        """None se il codice è già di un altro articolo."""
        altro = self.articolo_per_codice(a.codice)
        if altro is not None and altro.id != a.id:
            return None
        ora = adesso()
        with self.blocco:
            if a.id == 0:
                a.createdAt = a.updatedAt = ora
                a.id = self._inserisci(self.db, "articoli", a.per_db(con_id=False))
            else:
                prima = self.articolo(a.id)
                a.updatedAt = ora

                def lavoro(db):
                    self._aggiorna(db, "articoli", a.per_db(con_id=False), a.id)
                    # codice cambiato: per gli altri dispositivi il vecchio articolo non c'è più
                    if prima is not None and prima.codice != a.codice:
                        segna_eliminato(db, chiave_articolo(prima.codice), ora)
                self._transazione(lavoro)
        self.ricarica()
        self._modificato([LISTINO])
        return a.id

    def elimina_articolo(self, a):
        def lavoro(db):
            db.execute("DELETE FROM articoli WHERE id = ?", (a.id,))  # i movimenti vanno via con lui
            segna_eliminato(db, chiave_articolo(a.codice))
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([LISTINO, PREVENTIVI])

    def elimina_tutti_articoli(self):
        """Svuota il magazzino (solo gli articoli): non riscrive il file del listino."""
        ora = adesso()

        def lavoro(db):
            for r in db.execute("SELECT codice FROM articoli").fetchall():
                segna_eliminato(db, chiave_articolo(r[0]), ora)
            db.execute("DELETE FROM articoli")
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([PREVENTIVI])

    def movimenta_giacenza(self, a, delta, tipo, causale, riferimento=""):
        """Carico/scarico: aggiorna la giacenza e registra il movimento."""
        precedente = a.giacenza
        nuova = precedente + delta

        def lavoro(db):
            db.execute("UPDATE articoli SET giacenza = ?, updatedAt = ? WHERE id = ?", (nuova, adesso(), a.id))
            self._inserisci(db, "movimenti_magazzino", Movimento(
                uid=nuovo_uid(), articoloId=a.id, tipo=tipo, quantita=delta, giacenzaPrecedente=precedente, giacenzaNuova=nuova,
                causale=causale, riferimento=riferimento).per_db(con_id=False))
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([LISTINO, PREVENTIVI])
        return self.articolo(a.id)

    def movimenti(self, articolo_id):
        return [Movimento.da_riga(r) for r in self._query(
            "SELECT * FROM movimenti_magazzino WHERE articoloId = ? ORDER BY data DESC", (articolo_id,))]

    def articoli_per_codice(self):
        return {a.codice: a for a in (Articolo.da_riga(r) for r in self._query("SELECT * FROM articoli"))}

    def scrivi_listino(self, articoli):
        """Articoli letti dal listino: aggiorna quelli che ci sono (i movimenti restano), aggiunge i nuovi.
        Non avvisa la sincronizzazione: il file è già quello."""
        def lavoro(db):
            for a in articoli:
                if a.id > 0:
                    self._aggiorna(db, "articoli", a.per_db(con_id=False), a.id)
                else:
                    self._inserisci(db, "articoli", a.per_db(con_id=False), ignora=True)
        self._transazione(lavoro)
        self.ricarica()
        return len(articoli)

    def togli_listino_assenti(self, codici_presenti, origine=ORIGINE_LISTINO):
        """Toglie gli articoli del listino che non sono più nel file (quelli «manuali» e degli altri listini restano)."""
        if not codici_presenti:
            return 0
        return self._togli([r for r in self._query("SELECT id, codice FROM articoli WHERE origine = ?", (origine,))
                            if r["codice"] not in codici_presenti])

    def altri_listini(self):
        """I listini in più col numero dei loro articoli: [(origine, n)] in ordine di nome."""
        return [(r["origine"], r["n"]) for r in self._query(
            "SELECT origine, COUNT(*) AS n FROM articoli WHERE origine LIKE ? GROUP BY origine ORDER BY origine",
            (PREFISSO_LISTINO + "%",))]

    def togli_altro_listino(self, origine):
        """Toglie un listino in più con tutti i suoi articoli."""
        return self._togli(self._query("SELECT id, codice FROM articoli WHERE origine = ?", (origine,)))

    def _togli(self, righe):
        via = [r["id"] for r in righe]
        ora = adesso()

        def lavoro(db):
            for r in righe:
                segna_eliminato(db, chiave_articolo(r["codice"]), ora)
            for i in range(0, len(via), 500):
                pezzo = via[i:i + 500]
                db.execute(f"DELETE FROM articoli WHERE id IN ({','.join('?' * len(pezzo))})", pezzo)
        self._transazione(lavoro)
        if via:
            self.ricarica()
        return len(via)

    # ───────────────────────── preventivi ─────────────────────────
    def preventivo_con_righe(self, id_):
        r = self._query("SELECT * FROM preventivi WHERE id = ?", (id_,))
        if not r:
            return None
        righe = [RigaPreventivo.da_riga(x) for x in self._query(
            "SELECT * FROM righe_preventivo WHERE preventivoId = ? ORDER BY ordine", (id_,))]
        return Preventivo.da_riga(r[0]), righe

    def genera_numero(self, db=None):
        """«2026-007»: il più alto dell'anno + 1 (mai il conteggio: con dei buchi ripeterebbe un numero)."""
        prefisso = f"{datetime.now().year}-"
        righe = (db or self.db).execute("SELECT numero FROM preventivi WHERE numero LIKE ? || '%'",
                                        (prefisso,)).fetchall()
        massimo = 0
        for r in righe:
            try:
                n = int(str(r[0])[len(prefisso):])
            except ValueError:
                continue
            massimo = max(massimo, n)
        return f"{prefisso}{massimo + 1:03d}"

    def salva_preventivo(self, p, righe):
        """Testata e righe insieme; restituisce l'id del preventivo."""
        ora = adesso()

        def lavoro(db):
            if p.id == 0:
                if not p.numero:
                    p.numero = self.genera_numero(db)
                if not p.uid:
                    p.uid = nuovo_uid()
                p.createdAt = p.updatedAt = ora
                p.id = self._inserisci(db, "preventivi", p.per_db(con_id=False))
            else:
                p.updatedAt = ora
                self._aggiorna(db, "preventivi", p.per_db(con_id=False), p.id)
            db.execute("DELETE FROM righe_preventivo WHERE preventivoId = ?", (p.id,))
            for i, r in enumerate(righe):
                x = r.copia()
                x.preventivoId, x.ordine = p.id, i
                self._inserisci(db, "righe_preventivo", x.per_db(con_id=False))
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([PREVENTIVI])
        return p.id

    def cambia_stato(self, p, stato):
        with self.blocco:
            self.db.execute("UPDATE preventivi SET stato = ?, updatedAt = ? WHERE id = ?", (stato, adesso(), p.id))
        self.ricarica()
        self._modificato([PREVENTIVI])

    def elimina_preventivo(self, p):
        def lavoro(db):
            db.execute("DELETE FROM preventivi WHERE id = ?", (p.id,))  # le righe vanno via con lui
            segna_eliminato(db, p.uid)
        self._transazione(lavoro)
        self.ricarica()
        self._modificato([PREVENTIVI])

    # ───────────────────────── copie complete (file clienti / preventivi) ─────────────────────────
    def tutti_clienti(self):
        return [Cliente.da_riga(r) for r in self._query("SELECT * FROM clienti ORDER BY id")]

    def tutti_preventivi(self):
        return [Preventivo.da_riga(r) for r in self._query("SELECT * FROM preventivi ORDER BY id")]

    def tutte_righe(self):
        return [RigaPreventivo.da_riga(r) for r in self._query("SELECT * FROM righe_preventivo ORDER BY id")]

    def tutti_movimenti(self):
        return [Movimento.da_riga(r) for r in self._query("SELECT * FROM movimenti_magazzino ORDER BY id")]

    def sostituisci_clienti(self, nuovi):
        """Clienti del file al posto di quelli del computer; chi ha preventivi qui ma non è nel file resta
        (altrimenti i preventivi resterebbero senza cliente). Restituisce quanti ne ha tenuti così."""
        ora = adesso()

        def lavoro(db):
            tenuti = 0
            ids = {c.id for c in nuovi}
            uid_di = {int(r[0]): r[1] for r in db.execute("SELECT id, uid FROM clienti").fetchall()}
            morti = {r[0] for r in db.execute("SELECT uid FROM eliminati").fetchall()}
            con_prev = {int(r[0]) for r in db.execute("SELECT DISTINCT clienteId FROM preventivi").fetchall()}
            presenti = {int(r[0]) for r in db.execute("SELECT id FROM clienti").fetchall()}
            for id_ in presenti:
                if id_ in ids:
                    continue
                if id_ in con_prev:
                    tenuti += 1
                else:
                    db.execute("DELETE FROM clienti WHERE id = ?", (id_,))
                    segna_eliminato(db, uid_di.get(id_, ""), ora)
            for c in nuovi:
                if not c.uid:
                    c.uid = uid_di.get(c.id) or nuovo_uid()
                # tornato dal file dopo essere stato cancellato: diventa la modifica più recente, anche per gli altri
                if c.uid in morti:
                    c.updatedAt = ora
                    db.execute("DELETE FROM eliminati WHERE uid = ?", (c.uid,))
                if c.id in presenti:
                    self._aggiorna(db, "clienti", c.per_db(con_id=False), c.id)
                else:
                    self._inserisci(db, "clienti", c.per_db())
            return tenuti
        tenuti = self._transazione(lavoro)
        self.ricarica()
        return tenuti

    def sostituisci_preventivi(self, prev, righe, mov):
        """Preventivi, righe e movimenti del file al posto di quelli del computer. Se un preventivo è di un
        cliente che qui non c'è non tocca niente; i movimenti di articoli che qui non esistono si saltano.
        Restituisce quanti movimenti ha saltato."""
        id_clienti = {int(r["id"]) for r in self._query("SELECT id FROM clienti")}
        senza = sum(1 for p in prev if p.clienteId not in id_clienti)
        if senza:
            raise Avviso(T("Nel file ci sono {0} preventivi di clienti che non sono nel computer: scarica "
                           "prima il file dei clienti", senza))
        id_articoli = {int(r["id"]) for r in self._query("SELECT id FROM articoli")}
        id_prev = {p.id for p in prev}

        ora = adesso()

        def lavoro(db):
            saltati = 0
            prima = {int(r[0]): r[1] for r in db.execute("SELECT id, uid FROM preventivi").fetchall()}
            morti = {r[0] for r in db.execute("SELECT uid FROM eliminati").fetchall()}
            for p in prev:
                if not p.uid:
                    p.uid = prima.get(p.id) or nuovo_uid()
                if p.uid in morti:
                    p.updatedAt = ora
                    db.execute("DELETE FROM eliminati WHERE uid = ?", (p.uid,))
            restano = {p.uid for p in prev}
            for u in prima.values():
                if u not in restano:
                    segna_eliminato(db, u, ora)
            db.execute("DELETE FROM righe_preventivo")
            db.execute("DELETE FROM preventivi")
            db.execute("DELETE FROM movimenti_magazzino")
            for p in prev:
                self._inserisci(db, "preventivi", p.per_db(), sostituisci=True)
            for r in righe:
                if r.preventivoId in id_prev:
                    self._inserisci(db, "righe_preventivo", r.per_db())
            for m in mov:
                if m.articoloId in id_articoli:
                    if not m.uid:
                        m.uid = nuovo_uid()
                    self._inserisci(db, "movimenti_magazzino", m.per_db())
                else:
                    saltati += 1
            return saltati
        saltati = self._transazione(lavoro)
        self.ricarica()
        return saltati
