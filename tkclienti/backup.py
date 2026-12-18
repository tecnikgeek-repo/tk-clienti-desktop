"""File dei clienti (+ intestazione PDF) e dei preventivi (+ righe + movimenti), gemello di backup.dart:
stesso formato, stesso ordine dei campi, stessa impronta SHA-256 dell'app per telefono."""
import hashlib
import json

from tkclienti.archivio import Avviso
from tkclienti.json_android import json_android
from tkclienti.modelli import Cliente, Intestazione, Movimento, Preventivo, RigaPreventivo
from tkclienti.lingua import T

VERSIONE_BACKUP = 1


class Contenuto:
    def __init__(self, byte, conteggi):
        self.byte = byte
        self.conteggi = conteggi

    @property
    def hash(self):
        return hashlib.sha256(self.byte).hexdigest()


def _senza_uid(m):
    """I file clienti.json e preventivi.json restano nel formato di sempre: l'uid serve solo a Google Drive."""
    m.pop("uid", None)
    m.pop("rifNote", None)
    if not m.get("campi"):
        m.pop("campi", None)  # gli altri dati del cliente solo se ci sono: il file resta quello di sempre
    return m


def serializza_clienti(clienti, intestazione):
    """NB: niente data di esportazione dentro, se no l'impronta cambierebbe a ogni salvataggio."""
    ordinati = sorted(clienti, key=lambda c: c.id)
    radice = {"version": VERSIONE_BACKUP, "tipo": "clienti", "intestazione": intestazione.per_json(),
              "clienti": [_senza_uid(c.per_db()) for c in ordinati]}
    return Contenuto(json_android(radice).encode("utf-8"), {"clienti": len(ordinati)})


def serializza_preventivi(prev, righe, mov):
    p = sorted(prev, key=lambda x: x.id)
    r = sorted(righe, key=lambda x: x.id)
    m = sorted(mov, key=lambda x: x.id)
    radice = {"version": VERSIONE_BACKUP, "tipo": "solo-preventivi", "preventivi": [_senza_uid(x.per_db()) for x in p],
              "righe_preventivo": [x.per_db() for x in r], "movimenti": [_senza_uid(x.per_db()) for x in m]}
    return Contenuto(json_android(radice).encode("utf-8"),
                     {"preventivi": len(p), "righe": len(r), "movimenti": len(m)})


def _radice(byte):
    testo = byte.decode("utf-8", errors="replace")
    if testo.startswith("﻿"):
        testo = testo[1:]
    try:
        j = json.loads(testo)
    except ValueError:
        raise Avviso(T("Il file non è un file di tk-clienti")) from None
    if not isinstance(j, dict):
        raise Avviso(T("Il file non è un file di tk-clienti"))
    return j


def _lista(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def leggi_file_clienti(byte):
    """(clienti, intestazione o None)"""
    j = _radice(byte)
    versione = j.get("version") if isinstance(j.get("version"), (int, float)) else 0
    if versione > VERSIONE_BACKUP:
        raise Avviso(T("Versione del file ({0}) non supportata: aggiorna tk-clienti", int(versione)))
    if not isinstance(j.get("clienti"), list):
        raise Avviso(T("Nel file non ci sono clienti: forse hai scelto il file dei preventivi?"))
    it = j.get("intestazione")
    return ([Cliente.da_riga(c) for c in _lista(j["clienti"])],
            Intestazione.da_json(it) if isinstance(it, dict) else None)


def leggi_file_preventivi(byte):
    """(preventivi, righe, movimenti)"""
    j = _radice(byte)
    if not isinstance(j.get("preventivi"), list):
        raise Avviso(T("Nel file non ci sono preventivi: forse hai scelto il file dei clienti?"))
    return ([Preventivo.da_riga(x) for x in _lista(j["preventivi"])],
            [RigaPreventivo.da_riga(x) for x in _lista(j.get("righe_preventivo"))],
            [Movimento.da_riga(x) for x in _lista(j.get("movimenti"))])
