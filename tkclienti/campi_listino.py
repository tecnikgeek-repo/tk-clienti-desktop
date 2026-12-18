"""Quali dati degli articoli si vedono (Magazzino, scheda dell'articolo, ricerca nel preventivo, PDF) e in che ordine:
si sceglie nelle Impostazioni fra quelli fissi e le colonne in più trovate nei listini caricati (Marca, Modello…).
Le colonne in più stanno nel campo «campi» dell'articolo, in righe «Nome: valore» come i dati del cliente.
Porting di lib/dati/campi_listino.dart: stesse regole."""
import re

from tkclienti.campi_cliente import campi_compilati, leggi_campi
from tkclienti.formati import euro, numero
from tkclienti.lingua import T, mostra

# i dati fissi dell'articolo: chiave → nome
CAMPI_FISSI_LISTINO = {
    "codice": T("Codice"),
    "descrizione": T("Descrizione"),
    "prezzo": T("Prezzo del preventivo"),
    "prezzo_listino": T("Prezzo di listino"),
    "prezzo_rivenditore": T("Prezzo rivenditore"),
    "giacenza": T("Giacenza"),
    "unita_misura": T("U.M."),
    "ean13": T("EAN13"),
    "pagina": T("Pagina"),
}

# quelli che si vedono finché non si sceglie niente: come le versioni di prima
CAMPI_PREDEFINITI_LISTINO = ["codice", "prezzo", "giacenza", "descrizione"]

# le colonne in più hanno la chiave «col:Nome»
PREFISSO_COLONNA = "col:"


def campi_scelti(salvati):
    """I dati scelti nelle Impostazioni; se non si è scelto niente, quelli di sempre."""
    return list(salvati) if salvati else list(CAMPI_PREDEFINITI_LISTINO)


def chiave_colonna(nome):
    return f"{PREFISSO_COLONNA}{nome}"


def e_colonna(chiave):
    return chiave.startswith(PREFISSO_COLONNA)


def nome_campo_listino(chiave):
    if chiave in CAMPI_FISSI_LISTINO:
        return CAMPI_FISSI_LISTINO[chiave]
    return chiave[len(PREFISSO_COLONNA):] if e_colonna(chiave) else chiave


def nome_colonna(titolo):
    """Il titolo di una colonna come resta nei campi dell'articolo (niente a capo né «:»)."""
    return re.sub(r"\s+", " ", re.sub(r"[\r\n:]+", " ", titolo or "")).strip()


def chiave_confronto(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def valore_campo_listino(a, chiave):
    """Il valore di un dato per un articolo ('' = vuoto)."""
    if chiave == "codice":
        return a.codice
    if chiave == "descrizione":
        return a.descrizione
    if chiave == "prezzo":
        return euro(a.prezzo_vendita) if a.prezzo_vendita != 0 else ""
    if chiave == "prezzo_listino":
        return euro(a.prezzoListino) if a.prezzoListino != 0 else ""
    if chiave == "prezzo_rivenditore":
        return euro(a.prezzoRivenditore) if a.prezzoRivenditore != 0 else ""
    if chiave == "ean13":
        return a.ean13
    if chiave == "pagina":
        return "" if a.pagina is None else str(a.pagina)
    if chiave == "giacenza":
        return f"{numero(a.giacenza)} {mostra(a.unitaMisura)}" if a.giacenza != 0 else ""
    if chiave == "unita_misura":
        return mostra(a.unitaMisura)
    if not e_colonna(chiave) or not a.campi:
        return ""
    nome = chiave_confronto(nome_campo_listino(chiave))
    return next((c.valore for c in leggi_campi(a.campi) if chiave_confronto(c.nome) == nome), "")


def dettagli_pdf_articolo(a, scelti):
    """Nel PDF del preventivo, sotto la descrizione: le colonne in più scelte e l'EAN o la pagina se scelti.
    Prezzi e giacenza no: sono dati interni (il prezzo della riga è già nella tabella)."""
    return " · ".join(f"{nome_campo_listino(k)}: {valore_campo_listino(a, k).strip()}" for k in scelti
                      if (e_colonna(k) or k in ("ean13", "pagina")) and valore_campo_listino(a, k).strip())


def frase_colonne_nuove(nuove):
    """Avviso dopo il caricamento di un listino con colonne mai viste ('' = nessuna)."""
    if not nuove:
        return ""
    return (T(". {0}: {1}{2} (per vederle: Impostazioni › Dati degli articoli)", T('Colonna nuova') if len(nuove) == 1 else T('Colonne nuove'), ', '.join(nuove[:6]), '…' if len(nuove) > 6 else ''))


def campi_disponibili(colonne):
    """Tutti i dati fra cui scegliere: i fissi e le colonne in più viste nei listini."""
    return list(CAMPI_FISSI_LISTINO) + [chiave_colonna(c) for c in colonne]


def dati_articolo(a, scelti):
    """I dati compilati da mostrare di un articolo, nell'ordine scelto: (chiave, nome, valore)."""
    out = []
    for k in scelti:
        v = valore_campo_listino(a, k)
        if v.strip():
            out.append((k, nome_campo_listino(k), v))
    return out


def colonne_articolo(a, scelti):
    """Le colonne in più di un articolo nell'ordine scelto; senza scelta tutte, nell'ordine del file."""
    tutte = campi_compilati(a.campi)
    if not scelti:
        return tutte
    out = []
    for k in scelti:
        if e_colonna(k):
            c = next((c for c in tutte if chiave_confronto(c.nome) == chiave_confronto(nome_campo_listino(k))), None)
            if c is not None:
                out.append(c)
    return out
