"""Dati di tk-clienti: stesse tabelle e stessi campi dell'app per telefono (modelli.dart, schema 3).
L'ordine dei campi di per_db() è quello dei file clienti.json e preventivi.json: non cambiarlo."""
from tkclienti.formati import adesso


def _d(v, predefinito=0.0):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else float(predefinito)


def _i(v, predefinito=0):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else predefinito


def _s(v, predefinito=""):
    if v is None:
        return predefinito
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _int_o_niente(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ───────────────────────── cliente ─────────────────────────

class Cliente:
    CAMPI_TESTO = ("nome", "cognome", "telefono", "email", "piva", "codiceFiscale", "codiceSdi", "pec", "indirizzo",
                   "cap", "citta", "provincia", "note", "tag")

    def __init__(self, id=0, commissionePerc=-1.0, createdAt=None, updatedAt=None, uid="", rifNote="", campi="",
                 **testi):
        self.id = id
        self.campi = campi  # gli altri dati del cliente (Vettura, Targa, Km…), righe «Nome: valore», come in tk-note
        self.uid = uid  # codice unico, uguale su tutti i dispositivi (sincronizzazione)
        self.rifNote = rifNote  # uid della cartella del cliente in tk-note (legame della coppia)
        for k in self.CAMPI_TESTO:
            setattr(self, k, testi.get(k, ""))
        # commissione % propria del cliente; -1 = usa la percentuale predefinita delle Impostazioni
        self.commissionePerc = float(commissionePerc)
        self.createdAt = createdAt if createdAt is not None else adesso()
        self.updatedAt = updatedAt if updatedAt is not None else adesso()

    @property
    def nominativo(self):
        return " ".join(s for s in (self.nome, self.cognome) if s.strip())

    @property
    def indirizzo_completo(self):
        """«Via Roma 1 – 80100 Napoli NA»"""
        return " – ".join(s for s in (self.indirizzo, f"{self.cap} {self.citta} {self.provincia}".strip()) if s.strip())

    @classmethod
    def da_riga(cls, r):
        return cls(id=_i(r.get("id")), uid=_s(r.get("uid")), rifNote=_s(r.get("rifNote")), campi=_s(r.get("campi")),
                   commissionePerc=_d(r.get("commissionePerc"), -1),
                   createdAt=_i(r.get("createdAt"), adesso()), updatedAt=_i(r.get("updatedAt"), adesso()),
                   **{k: _s(r.get(k)) for k in cls.CAMPI_TESTO})

    def per_db(self, con_id=True):
        m = {"id": self.id} if con_id else {}
        m["uid"] = self.uid
        m["rifNote"] = self.rifNote
        for k in self.CAMPI_TESTO:
            m[k] = getattr(self, k)
        m["commissionePerc"] = float(self.commissionePerc)
        m["createdAt"] = self.createdAt
        m["updatedAt"] = self.updatedAt
        m["campi"] = self.campi
        return m

    def copia(self):
        return Cliente.da_riga(self.per_db())


# ───────────────────────── articolo e magazzino ─────────────────────────

ORIGINE_MANUALE = "manuale"
ORIGINE_LISTINO = "listino"
# listini in più (per esempio quelli nuovi dei fornitori): origine «listino:nome». Ognuno tiene i suoi articoli,
# rileggerlo aggiorna solo quelli; il listino principale (il file collegato) non li tocca.
PREFISSO_LISTINO = "listino:"


def origine_altro_listino(nome):
    return PREFISSO_LISTINO + nome


def da_altro_listino(origine):
    return (origine or "").startswith(PREFISSO_LISTINO)


def da_listino(origine):
    return origine == ORIGINE_LISTINO or da_altro_listino(origine)


def nome_altro_listino(origine):
    return origine[len(PREFISSO_LISTINO):] if da_altro_listino(origine) else ""


class Articolo:
    def __init__(self, id=0, codice="", descrizione="", prezzoListino=0.0, prezzoRivenditore=0.0, pagina=None,
                 ean13="", giacenza=0.0, unitaMisura="PZ", categoria="", note="", origine=ORIGINE_MANUALE,
                 createdAt=None, updatedAt=None, campi=""):
        self.id = id
        self.codice, self.descrizione = codice, descrizione
        # le altre colonne del listino (Marca, Modello, Colore…) in righe «Nome: valore», come i campi del cliente
        self.campi = campi
        self.prezzoListino, self.prezzoRivenditore = float(prezzoListino), float(prezzoRivenditore)
        self.pagina = pagina
        self.ean13 = ean13
        self.giacenza = float(giacenza)
        self.unitaMisura, self.categoria, self.note = unitaMisura, categoria, note
        # «listino» = arriva dal file Excel/CSV (la sincronizzazione può aggiornarlo o toglierlo);
        # «manuale» = aggiunto a mano, la sincronizzazione non lo tocca
        self.origine = origine
        self.createdAt = createdAt if createdAt is not None else adesso()
        self.updatedAt = updatedAt if updatedAt is not None else adesso()

    @property
    def prezzo_vendita(self):
        """Prezzo proposto nel preventivo: il rivenditore se c'è, altrimenti il listino."""
        return self.prezzoRivenditore if self.prezzoRivenditore > 0 else self.prezzoListino

    @classmethod
    def da_riga(cls, r):
        return cls(id=_i(r.get("id")), codice=_s(r.get("codice")), descrizione=_s(r.get("descrizione")),
                   prezzoListino=_d(r.get("prezzoListino")), prezzoRivenditore=_d(r.get("prezzoRivenditore")),
                   pagina=_int_o_niente(r.get("pagina")), ean13=_s(r.get("ean13")), giacenza=_d(r.get("giacenza")),
                   unitaMisura=_s(r.get("unitaMisura"), "PZ"), categoria=_s(r.get("categoria")),
                   note=_s(r.get("note")), origine=_s(r.get("origine"), ORIGINE_MANUALE),
                   createdAt=_i(r.get("createdAt"), adesso()), updatedAt=_i(r.get("updatedAt"), adesso()),
                   campi=_s(r.get("campi")))

    def per_db(self, con_id=True):
        m = {"id": self.id} if con_id else {}
        m.update({"codice": self.codice, "descrizione": self.descrizione, "prezzoListino": self.prezzoListino,
                  "prezzoRivenditore": self.prezzoRivenditore, "pagina": self.pagina, "ean13": self.ean13,
                  "giacenza": self.giacenza, "unitaMisura": self.unitaMisura, "categoria": self.categoria,
                  "note": self.note, "origine": self.origine, "campi": self.campi, "createdAt": self.createdAt,
                  "updatedAt": self.updatedAt})
        return m

    def copia(self):
        return Articolo.da_riga(self.per_db())


class Movimento:
    def __init__(self, id=0, articoloId=0, tipo="CARICO", quantita=0.0, giacenzaPrecedente=0.0, giacenzaNuova=0.0,
                 causale="", riferimento="", data=None, uid=""):
        self.id, self.articoloId, self.tipo = id, articoloId, tipo
        self.uid = uid
        self.quantita = float(quantita)
        self.giacenzaPrecedente, self.giacenzaNuova = float(giacenzaPrecedente), float(giacenzaNuova)
        self.causale, self.riferimento = causale, riferimento
        self.data = data if data is not None else adesso()

    @classmethod
    def da_riga(cls, r):
        return cls(id=_i(r.get("id")), uid=_s(r.get("uid")), articoloId=_i(r.get("articoloId")), tipo=_s(r.get("tipo")),
                   quantita=_d(r.get("quantita")), giacenzaPrecedente=_d(r.get("giacenzaPrecedente")),
                   giacenzaNuova=_d(r.get("giacenzaNuova")), causale=_s(r.get("causale")),
                   riferimento=_s(r.get("riferimento")), data=_i(r.get("data"), adesso()))

    def per_db(self, con_id=True):
        m = {"id": self.id} if con_id else {}
        m.update({"uid": self.uid, "articoloId": self.articoloId, "tipo": self.tipo, "quantita": self.quantita,
                  "giacenzaPrecedente": self.giacenzaPrecedente, "giacenzaNuova": self.giacenzaNuova,
                  "causale": self.causale, "riferimento": self.riferimento, "data": self.data})
        return m


# ───────────────────────── preventivo ─────────────────────────

STATI_PREVENTIVO = ["BOZZA", "INVIATO", "ACCETTATO", "RIFIUTATO"]


class Preventivo:
    def __init__(self, id=0, numero="", clienteId=0, data=None, validita=30, ivaPercentuale=22.0, scontoGlobale=0.0,
                 totaleImponibile=0.0, totaleIva=0.0, totale=0.0, note="", stato="BOZZA", commissionePerc=-1.0,
                 createdAt=None, updatedAt=None, uid=""):
        self.id, self.numero, self.clienteId = id, numero, clienteId
        self.uid = uid
        self.data = data if data is not None else adesso()
        self.validita = validita
        self.ivaPercentuale, self.scontoGlobale = float(ivaPercentuale), float(scontoGlobale)
        self.totaleImponibile, self.totaleIva, self.totale = float(totaleImponibile), float(totaleIva), float(totale)
        self.note, self.stato = note, stato
        # commissione % con cui è stato fatto (solo per la nota nel dettaglio); -1 = fatto prima delle commissioni
        self.commissionePerc = float(commissionePerc)
        self.createdAt = createdAt if createdAt is not None else adesso()
        self.updatedAt = updatedAt if updatedAt is not None else adesso()

    @classmethod
    def da_riga(cls, r):
        return cls(id=_i(r.get("id")), uid=_s(r.get("uid")), numero=_s(r.get("numero")), clienteId=_i(r.get("clienteId")),
                   data=_i(r.get("data"), adesso()), validita=_i(r.get("validita"), 30),
                   ivaPercentuale=_d(r.get("ivaPercentuale"), 22), scontoGlobale=_d(r.get("scontoGlobale")),
                   totaleImponibile=_d(r.get("totaleImponibile")), totaleIva=_d(r.get("totaleIva")),
                   totale=_d(r.get("totale")), note=_s(r.get("note")), stato=_s(r.get("stato"), "BOZZA"),
                   commissionePerc=_d(r.get("commissionePerc"), -1), createdAt=_i(r.get("createdAt"), adesso()),
                   updatedAt=_i(r.get("updatedAt"), adesso()))

    def per_db(self, con_id=True):
        m = {"id": self.id} if con_id else {}
        m.update({"uid": self.uid, "numero": self.numero, "clienteId": self.clienteId, "data": self.data, "validita": self.validita,
                  "ivaPercentuale": self.ivaPercentuale, "scontoGlobale": self.scontoGlobale,
                  "totaleImponibile": self.totaleImponibile, "totaleIva": self.totaleIva, "totale": self.totale,
                  "note": self.note, "stato": self.stato, "commissionePerc": self.commissionePerc,
                  "createdAt": self.createdAt, "updatedAt": self.updatedAt})
        return m

    def copia(self):
        return Preventivo.da_riga(self.per_db())


class RigaPreventivo:
    def __init__(self, id=0, preventivoId=0, ordine=0, codice="", descrizione="", quantita=1.0, unitaMisura="PZ",
                 prezzoUnitario=0.0, scontoPercentuale=0.0, articoloId=None):
        self.id, self.preventivoId, self.ordine = id, preventivoId, ordine
        self.codice, self.descrizione = codice, descrizione
        self.quantita = float(quantita)
        self.unitaMisura = unitaMisura
        self.prezzoUnitario, self.scontoPercentuale = float(prezzoUnitario), float(scontoPercentuale)
        self.articoloId = articoloId

    @property
    def totale_riga(self):
        lordo = self.quantita * self.prezzoUnitario
        return lordo - (lordo * self.scontoPercentuale / 100.0)

    @classmethod
    def da_riga(cls, r):
        return cls(id=_i(r.get("id")), preventivoId=_i(r.get("preventivoId")), ordine=_i(r.get("ordine")),
                   codice=_s(r.get("codice")), descrizione=_s(r.get("descrizione")),
                   quantita=_d(r.get("quantita"), 1), unitaMisura=_s(r.get("unitaMisura"), "PZ"),
                   prezzoUnitario=_d(r.get("prezzoUnitario")), scontoPercentuale=_d(r.get("scontoPercentuale")),
                   articoloId=_int_o_niente(r.get("articoloId")))

    def per_db(self, con_id=True):
        m = {"id": self.id} if con_id else {}
        m.update({"preventivoId": self.preventivoId, "ordine": self.ordine, "codice": self.codice,
                  "descrizione": self.descrizione, "quantita": self.quantita, "unitaMisura": self.unitaMisura,
                  "prezzoUnitario": self.prezzoUnitario, "scontoPercentuale": self.scontoPercentuale,
                  "articoloId": self.articoloId})
        return m

    def copia(self):
        return RigaPreventivo.da_riga(self.per_db())


def calcola_totali(righe, iva_percentuale, sconto_globale_perc):
    """(imponibile, iva, totale) come PreventivoRepository.calcolaTotali."""
    lordo = sum((r.totale_riga for r in righe), 0.0)
    imponibile = lordo - (lordo * sconto_globale_perc / 100.0)
    iva = imponibile * iva_percentuale / 100.0
    return imponibile, iva, imponibile + iva


# ───────────────────────── intestazione PDF ─────────────────────────

class Intestazione:
    CAMPI = ("ragioneSociale", "indirizzo", "cap", "citta", "provincia", "piva", "codiceFiscale", "telefono", "email",
             "pec", "sito", "iban", "noteFooter")

    def __init__(self, **v):
        for k in self.CAMPI:
            setattr(self, k, v.get(k, ""))

    def per_json(self):
        """Per il file clienti.json (ordine dei campi dell'app)."""
        return {k: getattr(self, k) for k in self.CAMPI}

    @classmethod
    def da_json(cls, j):
        return cls(**{k: _s(j.get(k)) for k in cls.CAMPI})

    def copia(self):
        return Intestazione.da_json(self.per_json())


# ───────────────────────── commissione agente ─────────────────────────

BASE_IMPONIBILE = "imponibile"
BASE_TOTALE = "totale"


class ConfigCommissione:
    def __init__(self, percentuale_default=0.0, base_calcolo=BASE_IMPONIBILE):
        self.percentuale_default = float(percentuale_default)
        self.base_calcolo = base_calcolo  # imponibile netto oppure totale IVA inclusa


def percentuale_effettiva(cliente_perc, cfg):
    """Quella del cliente se l'ha (≥ 0), altrimenti la predefinita."""
    return cliente_perc if cliente_perc >= 0 else cfg.percentuale_default


def base_commissione(p, cfg):
    return p.totale if cfg.base_calcolo == BASE_TOTALE else p.totaleImponibile


def commissione_preventivo(p, cliente_perc, cfg):
    """Commissione in euro con la percentuale ATTUALE del cliente (o la predefinita)."""
    return base_commissione(p, cfg) * percentuale_effettiva(cliente_perc, cfg) / 100.0
