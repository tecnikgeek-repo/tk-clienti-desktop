"""Numeri e date come l'app per telefono (formati.dart): «1.234,56 €», «12/10/2026», «12/10/2026 18:42».
Nelle altre lingue il formato di quella lingua: «€1,234.56» e «12 Oct 2026» in inglese, «1 234,56 €» in francese…"""
import re
import secrets
import time
from datetime import datetime

from tkclienti.lingua import LINGUA

# separatore delle migliaia e dei decimali; il simbolo dell'euro prima (inglese, cinese) o dopo il numero
_MIGLIAIA, _DECIMALI = {"en": (",", "."), "zh": (",", "."), "fr": ("\u202f", ","), "ru": ("\u00a0", ",")}.get(
    LINGUA, (".", ","))
_EURO_PRIMA = LINGUA in ("en", "zh")


def _mesi(formato):
    if LINGUA == "it":
        return None
    from PySide6.QtCore import QLocale
    loc = QLocale({"en": "en_GB", "zh": "zh_CN"}.get(LINGUA, LINGUA))
    tipo = {"breve": QLocale.FormatType.ShortFormat, "lungo": QLocale.FormatType.LongFormat,
            "lettera": QLocale.FormatType.NarrowFormat}[formato]
    if LINGUA == "ru" and formato != "lettera":
        # «янв.», «января»: nelle intestazioni serve il nominativo («январь»)
        return [loc.standaloneMonthName(m, tipo) for m in range(1, 13)]
    return [loc.monthName(m, tipo) for m in range(1, 13)]


MESI_BREVI = _mesi("breve") or ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
MESI = _mesi("lungo") or ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
                          "settembre", "ottobre", "novembre", "dicembre"]
# iniziali dei mesi sotto le barre della Panoramica
INIZIALI_MESI = list("GFMAMGLASOND") if LINGUA == "it" else \
    [str(m) for m in range(1, 13)] if LINGUA == "zh" else [x[:1].upper() for x in _mesi("lettera")]


def adesso():
    return int(time.time() * 1000)


def arrotonda(v):
    """Arrotondamento come round() di Dart: le metà si allontanano dallo zero (Python arrotonda al pari)."""
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


def _migliaia(cifre):
    out = []
    for i, c in enumerate(cifre):
        if i > 0 and (len(cifre) - i) % 3 == 0:
            out.append(_MIGLIAIA)
        out.append(c)
    return "".join(out)


def numero(v):
    """«1.234,56» (sempre due decimali)."""
    negativo = v < 0
    centesimi = arrotonda(abs(v) * 100)
    t = f"{_migliaia(str(centesimi // 100))}{_DECIMALI}{centesimi % 100:02d}"
    return "-" + t if negativo and centesimi > 0 else t


def euro(v):
    """«1.234,56 €» (spazio non separabile prima del simbolo, come il telefono); «€1,234.56» in inglese."""
    if _EURO_PRIMA:
        t = numero(v)
        return f"-€{t[1:]}" if t.startswith("-") else f"€{t}"
    return f"{numero(v)} €"


def euro_tondo(v):
    """«12.400 €» senza decimali se intero: le cifre grandi della home."""
    if v % 1 == 0:
        segno, cifre = "-" if v < 0 else "", _migliaia(str(int(abs(v))))
        return f"{segno}€{cifre}" if _EURO_PRIMA else f"{segno}{cifre} €"
    return euro(v)


def percentuale(v):
    """5 → «5», 5,5 → «5,5», 5,25 → «5,25»."""
    if v % 1 == 0:
        return str(int(v))
    t = numero(v).rstrip("0")
    return t[:-1] if t.endswith(_DECIMALI) else t


def _dt(ms):
    return datetime.fromtimestamp(ms / 1000)


def data(ms):
    """«12/10/2026» («12 Oct 2026» in inglese, «12.10.2026» in russo, «2026-10-12» in cinese)"""
    d = _dt(ms)
    if LINGUA == "en":
        return f"{d.day:02d} {MESI_BREVI[d.month - 1]} {d.year}"
    if LINGUA == "zh":
        return f"{d.year}-{d.month:02d}-{d.day:02d}"
    return f"{d.day:02d}{'.' if LINGUA == 'ru' else '/'}{d.month:02d}{'.' if LINGUA == 'ru' else '/'}{d.year}"


def data_ora(ms):
    """«12/10/2026 18:42»"""
    d = _dt(ms)
    return f"{data(ms)} {d.hour:02d}:{d.minute:02d}"


def data_lunga(ms):
    """«12 ott 2026» (PDF); «2026年10月12日» in cinese"""
    d = _dt(ms)
    if LINGUA == "zh":
        return f"{d.year}年{d.month}月{d.day}日"
    if LINGUA in ("en", "it"):
        return f"{d.day:02d} {MESI_BREVI[d.month - 1]} {d.year}"
    from PySide6.QtCore import QDate, QLocale
    return QLocale(LINGUA).toString(QDate(d.year, d.month, d.day), "dd MMM yyyy")


def leggi_numero(s):
    """Numero scritto a mano: «1.234,56», «1234,56», «1234.56», «12,5 €» → numero (0 se non si capisce)."""
    t = (s or "").strip().replace("€", "").replace(" ", "").replace(" ", "").replace("\u202f", "")
    t = t.replace("%", "").replace("−", "-")
    if not t:
        return 0.0
    virgola, punto = "," in t, "." in t
    if _DECIMALI == ".":  # inglese e cinese: «1,234.56», «1,500» = millecinquecento, «12,5» = dodici e mezzo
        if virgola and punto:
            t = t.replace(",", "")
        elif virgola:
            t = t.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    elif virgola and punto:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif virgola:
        t = t.replace(",", ".")
    elif punto and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")  # «1.500» = millecinquecento
    try:
        v = float(t)
    except ValueError:
        return 0.0
    return v if v == v and v not in (float("inf"), float("-inf")) else 0.0


def per_campo(v):
    """Numero nel campo di modifica: intero senza decimali, altrimenti con la virgola."""
    if v % 1 == 0:
        return str(int(v))
    t = repr(float(v))
    if "e" in t:
        t = f"{v:.4f}"
    return t.replace(".", _DECIMALI)


def nuovo_uid():
    """Codice unico di 32 cifre esadecimali (come nuovoUid() dell'app)."""
    return secrets.token_hex(16)
