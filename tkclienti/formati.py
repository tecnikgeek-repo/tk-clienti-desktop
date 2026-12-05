"""Numeri e date come l'app per telefono (formati.dart): «1.234,56 €», «12/10/2026», «12/10/2026 18:42»."""
import re
import secrets
import time
from datetime import datetime

MESI_BREVI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def adesso():
    return int(time.time() * 1000)


def arrotonda(v):
    """Arrotondamento come round() di Dart: le metà si allontanano dallo zero (Python arrotonda al pari)."""
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


def _migliaia(cifre):
    out = []
    for i, c in enumerate(cifre):
        if i > 0 and (len(cifre) - i) % 3 == 0:
            out.append(".")
        out.append(c)
    return "".join(out)


def numero(v):
    """«1.234,56» (sempre due decimali)."""
    negativo = v < 0
    centesimi = arrotonda(abs(v) * 100)
    t = f"{_migliaia(str(centesimi // 100))},{centesimi % 100:02d}"
    return "-" + t if negativo and centesimi > 0 else t


def euro(v):
    """«1.234,56 €» (spazio non separabile prima del simbolo, come il telefono)."""
    return f"{numero(v)} €"


def euro_tondo(v):
    """«12.400 €» senza decimali se intero: le cifre grandi della home."""
    if v % 1 == 0:
        return f"{'-' if v < 0 else ''}{_migliaia(str(int(abs(v))))} €"
    return euro(v)


def percentuale(v):
    """5 → «5», 5,5 → «5,5», 5,25 → «5,25»."""
    if v % 1 == 0:
        return str(int(v))
    t = numero(v).rstrip("0")
    return t[:-1] if t.endswith(",") else t


def _dt(ms):
    return datetime.fromtimestamp(ms / 1000)


def data(ms):
    """«12/10/2026»"""
    d = _dt(ms)
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def data_ora(ms):
    """«12/10/2026 18:42»"""
    d = _dt(ms)
    return f"{data(ms)} {d.hour:02d}:{d.minute:02d}"


def data_lunga(ms):
    """«12 ott 2026» (PDF)"""
    d = _dt(ms)
    return f"{d.day:02d} {MESI_BREVI[d.month - 1]} {d.year}"


def leggi_numero(s):
    """Numero scritto a mano: «1.234,56», «1234,56», «1234.56», «12,5 €» → numero (0 se non si capisce)."""
    t = (s or "").strip().replace("€", "").replace(" ", "").replace(" ", "").replace("%", "")
    if not t:
        return 0.0
    virgola, punto = "," in t, "." in t
    if virgola and punto:
        t = t.replace(".", "").replace(",", ".")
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
    return t.replace(".", ",")


def nuovo_uid():
    """Codice unico di 32 cifre esadecimali (come nuovoUid() dell'app)."""
    return secrets.token_hex(16)
