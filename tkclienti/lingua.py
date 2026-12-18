"""Lingua del programma. I testi nel codice sono in italiano: T("Salva") dà la traduzione di lingue.py.

    T("Salva\\tCtrl+S")              scorciatoia, spazi e puntini finali restano fuori dalla traduzione
    T("Pagina {0} di {1}", 3, 10)    con argomenti il testo è un modello per str.format

Una traduzione che manca resta in italiano (tests/prova_lingue.py le elenca). La lingua si legge all'avvio
(impostazione «lingua» in impostazioni.json, nella cartella dei dati). Come lingua.py di tk-pdf."""
import os
import re

# italiano sempre in fondo all'elenco
LINGUE = (("en", "English"), ("fr", "Français"), ("es", "Español"), ("ru", "Русский"), ("zh", "中文"),
          ("it", "Italiano"))
CODICI = tuple(c for c, _ in LINGUE)
QT = {"en": "en_GB", "fr": "fr_FR", "es": "es_ES", "ru": "ru_RU", "zh": "zh_CN", "it": "it_IT"}  # QLocale
PAYPAL = {"en": "en_US", "fr": "fr_FR", "es": "es_ES", "ru": "ru_RU", "zh": "zh_CN", "it": "it_IT"}
_PEZZI = re.compile(r"^(\s*(?::\w+: ?)?\s*)(.*?)((?: \((?:Ctrl|⌘)\+[^)]*\)|\t.*)?\s*)$", re.S)


def _impostazioni():
    from tkclienti.util import Settings  # qui e non in cima: util usa T() nelle sue funzioni
    return Settings()


def di_sistema():
    """Prima lingua di Windows (o del Mac, o di Linux) fra quelle disponibili; altrimenti inglese."""
    from PySide6.QtCore import QLocale
    for nome in QLocale.system().uiLanguages():
        codice = nome.replace("_", "-").split("-")[0].lower()
        if codice in CODICI:
            return codice
    return "en"


def scelta():
    """«auto» oppure il codice scelto. Chi usava già tk-clienti prima delle traduzioni resta in italiano."""
    s = _impostazioni()
    v = s.value("lingua", "")
    if v != "auto" and v not in CODICI:
        v = "it" if s.value("welcome_ok") is not None else "auto"
        s.setValue("lingua", v)
    return v


def scegli(codice):
    _impostazioni().setValue("lingua", codice)


def effettiva(codice):
    return di_sistema() if codice == "auto" else codice


def _iniziale():
    prova = os.environ.get("TKCLIENTI_LINGUA", "")  # collaudi
    if prova in CODICI:
        return prova
    try:
        return effettiva(scelta())
    except Exception:  # noqa: BLE001 - cartella dei dati illeggibile: si decide dal sistema
        return di_sistema()


LINGUA = _iniziale()


def _catalogo(codice):
    if codice == "it":
        return {}
    from tkclienti.lingue import ORDINE, TESTI
    i = ORDINE.index(codice)
    return {it: voci[i] for it, voci in TESTI.items()}


_TESTI = _catalogo(LINGUA)


def cerca(testo, catalogo):
    """Traduzione di `testo`, None se manca."""
    if testo in catalogo:
        return catalogo[testo]
    prima, nucleo, dopo = _PEZZI.match(testo).groups()
    if nucleo in catalogo:
        return prima + catalogo[nucleo] + dopo
    if nucleo.endswith("…") and nucleo[:-1] in catalogo:
        return prima + catalogo[nucleo[:-1]] + "…" + dopo
    return None


def T(testo, *valori):
    if LINGUA != "it":
        testo = cerca(testo, _TESTI) or testo
    return testo.format(*valori) if valori else testo


def mostra(testo):
    """Un testo che viene dai dati (stato, causale, unità di misura: salvati in italiano, li leggono anche il telefono
    e tk-note): tradotto se lo conosciamo, altrimenti com'è."""
    if LINGUA == "it" or not testo:
        return testo
    return cerca(testo, _TESTI) or testo


def noti(*testi):
    """Elenco dei testi salvati nei dati che mostra() sa tradurre: lo controlla tests/prova_lingue.py."""
    return testi


def in_lingua(testo, codice):
    """Un testo in una lingua diversa da quella in uso."""
    return cerca(testo, _catalogo(codice)) or testo


def decimale(testo):
    """Virgola o punto nei numeri già scritti col punto."""
    return testo if LINGUA in ("en", "zh") else testo.replace(".", ",")
