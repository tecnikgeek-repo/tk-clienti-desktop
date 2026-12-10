"""Listino prodotti da file Excel (.xlsx) o CSV e riscrittura del file Excel con anche gli articoli aggiunti a mano.
Gemello di listino.dart dell'app per telefono: stesse colonne, stesse regole, stessa impronta degli articoli."""
import hashlib
import io
import re
import zipfile
import xml.etree.ElementTree as ET

from tkclienti.formati import adesso, leggi_numero
from tkclienti.json_android import double_java
from tkclienti.modelli import ORIGINE_LISTINO, ORIGINE_MANUALE, Articolo, da_altro_listino


class LetturaListino:
    def __init__(self, articoli, codici_visti, totali, errori):
        self.articoli = articoli  # da scrivere (id > 0 = aggiorna); quelli «manuali» sono già esclusi
        self.codici_visti = codici_visti  # tutti i codici del file (servono a togliere quelli spariti)
        self.totali = totali
        self.errori = errori


def leggi_listino(dati, nome_file, esistenti, origine=ORIGINE_LISTINO):
    """Legge il file in base all'estensione. esistenti = articoli attuali per codice; origine = di quale listino
    sono gli articoli (il principale o uno in più)."""
    nome = nome_file.lower()
    if nome.endswith(".xlsx"):
        return leggi_xlsx(dati, esistenti, origine)
    if nome.endswith(".csv"):
        return leggi_csv(dati, esistenti, origine)
    return LetturaListino([], set(), 0, ["Estensione non riconosciuta (serve .xlsx o .csv)"])


def _double(t):
    """double.tryParse di Dart: numeri col punto, anche «1.2E-3»; None se non è un numero."""
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?|[+-]?(Infinity|NaN)", t):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _numero(s, predefinito):
    if not s.strip():
        return predefinito
    t = s.strip().replace("€", "").replace(" ", "")
    # nel foglio Excel i numeri sono già col punto («12.5», «1.2E-3»); a mano possono avere la virgola
    v = _double(t)
    if v is not None:
        return v
    return leggi_numero(t) if re.search(r"\d", t) else predefinito


def _intero(s):
    try:
        return int(s.strip()) if re.fullmatch(r"[+-]?\d+", s.strip()) else None
    except ValueError:
        return None


def _salta(e, origine):
    """Articolo che questo listino non tocca: quello aggiunto a mano, e per il listino principale quello di un listino
    in più (l'ultimo listino importato vince)."""
    return e is not None and (e.origine == ORIGINE_MANUALE or (origine == ORIGINE_LISTINO and da_altro_listino(e.origine)))


def _componi(codice, e, descrizione, listino, rivenditore, ean, pagina, giacenza, origine=ORIGINE_LISTINO):
    return Articolo(
        id=e.id if e else 0, codice=codice, descrizione=descrizione, prezzoListino=listino,
        prezzoRivenditore=rivenditore, ean13=ean, pagina=pagina, giacenza=giacenza,
        unitaMisura=e.unitaMisura if e else "PZ", categoria=e.categoria if e else "", note=e.note if e else "",
        origine=origine, createdAt=e.createdAt if e else adesso(), updatedAt=adesso())


# ───────────────────────── Excel ─────────────────────────

def _colonna(rif):
    """«A1» → 0, «B7» → 1, «AA3» → 26"""
    if not rif:
        return -1
    n = 0
    for c in rif:
        if "A" <= c <= "Z":
            n = n * 26 + (ord(c) - 64)
        else:
            break
    return n - 1


def _locale(tag):
    return tag.rsplit("}", 1)[-1]


def _testi(el, nome="t"):
    return "".join((x.text or "") for x in el.iter() if _locale(x.tag) == nome)


def leggi_xlsx(dati, esistenti, origine=ORIGINE_LISTINO):
    try:
        z = zipfile.ZipFile(io.BytesIO(dati))
        nomi = set(z.namelist())

        def testo(nome):
            return z.read(nome) if nome in nomi else None

        condivise = []
        ss = testo("xl/sharedStrings.xml")
        if ss is not None:
            for si in ET.fromstring(ss).iter():
                if _locale(si.tag) == "si":
                    condivise.append(_testi(si))
        foglio = testo("xl/worksheets/sheet1.xml")
        if foglio is None:
            return LetturaListino([], set(), 0, ["File XLSX non valido: foglio principale non trovato"])
        righe = []
        for row in ET.fromstring(foglio).iter():
            if _locale(row.tag) != "row":
                continue
            riga = []
            for c in row:
                if _locale(c.tag) != "c":
                    continue
                tipo = c.get("t")
                if tipo == "inlineStr":
                    valore = _testi(c)
                else:
                    v = next(((x.text or "") for x in c if _locale(x.tag) == "v"), "")
                    if tipo == "s":
                        i = _intero(v)
                        valore = condivise[i] if i is not None and 0 <= i < len(condivise) else ""
                    elif tipo == "b":
                        valore = "TRUE" if v == "1" else "FALSE"
                    else:
                        valore = v
                col = _colonna(c.get("r"))
                if col >= 0:
                    while len(riga) <= col:
                        riga.append("")
                    riga[col] = valore
                else:
                    riga.append(valore)
            righe.append(riga)
    except Exception:  # noqa: BLE001
        return LetturaListino([], set(), 0, ["Il foglio di calcolo non si legge: controlla che sia un file .xlsx"])
    if not righe:
        return LetturaListino([], set(), 0, ["Foglio vuoto"])

    intestazione = [h.lower().strip() for h in righe[0]]

    def indice(nomi):
        for n in nomi:
            if n in intestazione:
                return intestazione.index(n)
        return -1

    i_codice = indice(["codice"])
    i_descr = indice(["descrizione", "denominazione"])
    i_listino = indice(["prezzo_listino", "listino", "prezzo listino", "listino €", "listino euro", "prezzo"])
    i_riv = indice(["prezzo_rivenditore", "rivenditore", "prezzo rivenditore", "netto"])
    i_ean = indice(["ean13", "ean", "barcode"])
    i_pag = indice(["pagina", "pagina_catalogo", "pagina catalogo", "pag."])
    i_gia = indice(["giacenza", "stock", "qta", "quantita"])
    if i_codice < 0:
        return LetturaListino([], set(), len(righe) - 1, ["Colonna 'codice' non trovata nell'intestazione"])

    def cella(r, i):
        return "" if i < 0 or i >= len(r) else r[i]

    per_codice, visti = {}, set()
    for r in righe[1:]:
        codice = cella(r, i_codice).strip()
        if not codice:
            continue
        visti.add(codice)
        e = esistenti.get(codice)
        if _salta(e, origine):
            continue  # aggiunto a mano (o di un altro listino): resta il suo
        listino = _numero(cella(r, i_listino), e.prezzoListino if e else 0.0) if i_listino >= 0 else \
            (e.prezzoListino if e else 0.0)
        per_codice[codice] = _componi(
            codice, e,
            cella(r, i_descr).strip() if i_descr >= 0 else (e.descrizione if e else ""),
            listino,
            _numero(cella(r, i_riv), listino) if i_riv >= 0 else listino,
            cella(r, i_ean).strip() if i_ean >= 0 else (e.ean13 if e else ""),
            _intero(cella(r, i_pag)) if i_pag >= 0 else (e.pagina if e else None),
            _numero(cella(r, i_gia), e.giacenza if e else 0.0) if i_gia >= 0 else (e.giacenza if e else 0.0),
            origine)
    return LetturaListino(list(per_codice.values()), visti, len(righe) - 1, [])


# ───────────────────────── CSV ─────────────────────────

def _campi_csv(riga, sep):
    """Riga CSV con le virgolette («"a;b"» è un campo solo, «""» è una virgoletta)."""
    out, b, tra, i = [], [], False, 0
    while i < len(riga):
        c = riga[i]
        if c == '"' and tra and i + 1 < len(riga) and riga[i + 1] == '"':
            b.append('"')
            i += 1
        elif c == '"':
            tra = not tra
        elif c == sep and not tra:
            out.append("".join(b))
            b = []
        else:
            b.append(c)
        i += 1
    out.append("".join(b))
    return out


def leggi_csv(dati, esistenti, origine=ORIGINE_LISTINO):
    """Intestazione codice;descrizione;prezzo_listino;prezzo_rivenditore;ean13;pagina;giacenza
    (punto e virgola come Excel italiano, oppure virgola)."""
    testo = dati.decode("utf-8", errors="replace")
    if testo.startswith("﻿"):
        testo = testo[1:]
    errori, per_codice, visti = [], {}, set()
    intestazione, totali = None, 0
    for n, grezza in enumerate(re.split(r"\r\n|\r|\n", testo)):
        riga = grezza.strip()
        if not riga:
            continue
        campi = _campi_csv(riga, ";" if ";" in riga else ",")
        if intestazione is None:
            intestazione = [c.strip().lower() for c in campi]
            continue
        totali += 1

        def cella(nome, h=intestazione, campi=campi):
            i = h.index(nome) if nome in h else -1
            return "" if i < 0 or i >= len(campi) else campi[i]

        codice = cella("codice").strip()
        if not codice:
            errori.append(f"Riga {n + 1}: codice mancante")
            continue
        visti.add(codice)
        e = esistenti.get(codice)
        if _salta(e, origine):
            continue

        def oppure(v, altro):
            return altro if not v.strip() else v
        pagina = _intero(cella("pagina"))
        per_codice[codice] = _componi(
            codice, e, oppure(cella("descrizione"), e.descrizione if e else ""),
            _numero(cella("prezzo_listino"), e.prezzoListino if e else 0.0),
            _numero(cella("prezzo_rivenditore"), e.prezzoRivenditore if e else 0.0),
            oppure(cella("ean13"), e.ean13 if e else ""),
            pagina if pagina is not None else (e.pagina if e else None),
            _numero(cella("giacenza"), e.giacenza if e else 0.0), origine)
    return LetturaListino(list(per_codice.values()), visti, totali, errori)


# ───────────────────────── riscrittura Excel ─────────────────────────

def _xml(s):
    out = []
    for ch in s:
        c = ord(ch)
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == '"':
            out.append("&quot;")
        elif ch == "'":
            out.append("&apos;")
        else:
            # i caratteri di controllo non sono ammessi in XML 1.0 (tranne tab, a capo)
            out.append(" " if c < 0x20 and c not in (0x09, 0x0A, 0x0D) else ch)
    return "".join(out)


def _lettera(i):
    n, s = i, ""
    while n >= 0:
        s = chr(65 + n % 26) + s
        n = n // 26 - 1
    return s


def _foglio(articoli):
    b = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']

    def testo(col, riga, v):
        b.append(f'<c r="{_lettera(col)}{riga}" t="inlineStr"><is><t xml:space="preserve">{_xml(v)}</t></is></c>')

    def num(col, riga, v):
        b.append(f'<c r="{_lettera(col)}{riga}"><v>{int(v) if v == int(v) else double_java(v)}</v></c>')

    b.append('<row r="1">')
    for i, t in enumerate(["codice", "descrizione", "prezzo_listino", "prezzo_rivenditore", "ean13", "pagina",
                           "giacenza", "origine"]):
        testo(i, 1, t)
    b.append("</row>")
    for i, a in enumerate(articoli):
        r = i + 2
        b.append(f'<row r="{r}">')
        testo(0, r, a.codice)
        testo(1, r, a.descrizione)
        num(2, r, a.prezzoListino)
        num(3, r, a.prezzoRivenditore)
        testo(4, r, a.ean13)
        if a.pagina is not None:
            num(5, r, float(a.pagina))
        else:
            testo(5, r, "")
        num(6, r, a.giacenza)
        testo(7, r, a.origine)
        b.append("</row>")
    b.append("</sheetData></worksheet>")
    return "".join(b)


_TIPI = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="xml" ContentType="application/xml"/>'
         '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
         'spreadsheetml.sheet.main+xml"/>'
         '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
         'spreadsheetml.worksheet+xml"/>'
         '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
         'spreadsheetml.styles+xml"/>'
         '</Types>')
_REL_RADICE = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
               'officeDocument" Target="xl/workbook.xml"/>'
               '</Relationships>')
_REL_CARTELLA = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'worksheet" Target="worksheets/sheet1.xml"/>'
                 '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'styles" Target="styles.xml"/>'
                 '</Relationships>')
_CARTELLA = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
             'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
             '<sheets><sheet name="Listino" sheetId="1" r:id="rId1"/></sheets></workbook>')
_STILI = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
          '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
          '<borders count="1"><border/></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
          '</styleSheet>')


def scrivi_xlsx(articoli):
    """File Excel del listino: codice | descrizione | prezzo_listino | prezzo_rivenditore | ean13 | pagina |
    giacenza | origine"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, t in (("[Content_Types].xml", _TIPI), ("_rels/.rels", _REL_RADICE),
                        ("xl/_rels/workbook.xml.rels", _REL_CARTELLA), ("xl/workbook.xml", _CARTELLA),
                        ("xl/styles.xml", _STILI), ("xl/worksheets/sheet1.xml", _foglio(articoli))):
            z.writestr(nome, t.encode("utf-8"))
    return buf.getvalue()


def hash_articoli(articoli):
    """Impronta degli articoli come la calcola l'app (stessa stringa, stesso SHA-256)."""
    parti = []
    for a in articoli:
        parti.append(f"{a.codice}|{a.descrizione}|{double_java(a.prezzoListino)}|{double_java(a.prezzoRivenditore)}|"
                     f"{a.ean13}|{'' if a.pagina is None else a.pagina}|{double_java(a.giacenza)}|{a.origine}\n")
    return hashlib.sha256("".join(parti).encode("utf-8")).hexdigest()
