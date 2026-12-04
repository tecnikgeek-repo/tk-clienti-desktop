"""JSON scritto ESATTAMENTE come l'app per telefono (json_android.dart, a sua volta uguale a org.json di Android,
JSONObject.toString(2)) e numeri come Double.toString di Java.

Serve perché i file clienti.json / preventivi.json collegati hanno un'impronta SHA-256: scrivendo byte identici
telefono e computer riconoscono che il file è già aggiornato e non creano copie in conflitto su Dropbox/Drive."""
import math


def double_java(d):
    """Double.toString di Java: «12.5», «12.0», «1.0E7», «1.2345E-4»."""
    d = float(d)
    if math.isnan(d):
        return "NaN"
    if math.isinf(d):
        return "Infinity" if d > 0 else "-Infinity"
    if d == 0:
        return "-0.0" if math.copysign(1, d) < 0 else "0.0"
    a = abs(d)
    if 1e-3 <= a < 1e7:
        t = repr(d)  # la cifra più corta che torna uguale, come Dart
        if "e" in t:  # Python passa alla notazione scientifica prima di Dart (es. 1e-3 resta 0.001 in Dart)
            t = format(d, "f").rstrip("0")
            if t.endswith("."):
                t += "0"
        return t if "." in t else t + ".0"
    # notazione scientifica: le cifre più corte (repr) con una cifra prima del punto, «E» ed esponente senza «+»
    from decimal import Decimal
    segno, cifre, esp = Decimal(repr(d)).as_tuple()
    cifre = "".join(map(str, cifre)).lstrip("0") or "0"
    esponente = len(cifre) + esp - 1 if cifre != "0" else 0
    resto = cifre[1:].rstrip("0")
    return f"{'-' if segno else ''}{cifre[0]}.{resto or '0'}E{esponente}"


def numero_json(n):
    """Numero Java: double per i decimali, int per gli interi; un double intero si scrive senza «.0»."""
    if isinstance(n, int):
        return str(n)
    d = float(n)
    if math.isnan(d) or math.isinf(d):
        raise ValueError(f"Numero non valido nel JSON: {d}")
    if d == 0 and math.copysign(1, d) < 0:
        return "-0"
    if d == math.trunc(d) and abs(d) < 9.2e18:
        return str(int(d))
    return double_java(d)


def _stringa(s):
    out = ['"']
    for ch in s:
        c = ord(ch)
        if c in (0x22, 0x5C, 0x2F):  # " \ e / (Android lo scrive come \/)
            out.append("\\" + ch)
        elif c == 0x09:
            out.append("\\t")
        elif c == 0x08:
            out.append("\\b")
        elif c == 0x0A:
            out.append("\\n")
        elif c == 0x0D:
            out.append("\\r")
        elif c == 0x0C:
            out.append("\\f")
        elif c <= 0x1F:
            out.append(f"\\u{c:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def json_android(valore, rientro=2):
    """JSONObject.toString(2) di Android; i dizionari tengono l'ordine d'inserimento."""
    out = []
    passo = " " * rientro

    def scrivi(v, livello):
        if v is None:
            out.append("null")
        elif isinstance(v, bool):
            out.append("true" if v else "false")
        elif isinstance(v, (int, float)):
            out.append(numero_json(v))
        elif isinstance(v, str):
            out.append(_stringa(v))
        elif isinstance(v, dict):
            if not v:
                out.append("{}")
                return
            out.append("{")
            for i, (k, x) in enumerate(v.items()):
                if i:
                    out.append(",")
                out.append("\n" + passo * (livello + 1))
                out.append(_stringa(str(k)))
                out.append(": ")
                scrivi(x, livello + 1)
            out.append("\n" + passo * livello + "}")
        elif isinstance(v, (list, tuple)):
            if not v:
                out.append("[]")
                return
            out.append("[")
            for i, x in enumerate(v):
                if i:
                    out.append(",")
                out.append("\n" + passo * (livello + 1))
                scrivi(x, livello + 1)
            out.append("\n" + passo * livello + "]")
        else:
            out.append(_stringa(str(v)))

    scrivi(valore, 0)
    return "".join(out)
