"""Listino prodotti da file Excel (.xlsx) o CSV e riscrittura del file Excel con anche gli articoli aggiunti a mano.
Gemello di listino.dart dell'app per telefono: stesse colonne, stesse regole, stessa impronta degli articoli."""
import hashlib
import io
import re
import zipfile
import xml.etree.ElementTree as ET

from tkclienti.campi_cliente import Campo, leggi_campi, scrivi_campi
from tkclienti.campi_listino import chiave_confronto, nome_colonna
from tkclienti.formati import adesso, leggi_numero
from tkclienti.json_android import double_java
from tkclienti.modelli import ORIGINE_LISTINO, ORIGINE_MANUALE, Articolo, da_altro_listino
from tkclienti.lingua import T


class LetturaListino:
    def __init__(self, articoli, codici_visti, totali, errori, colonne=None):
        self.articoli = articoli  # da scrivere (id > 0 = aggiorna); quelli «manuali» sono già esclusi
        self.codici_visti = codici_visti  # tutti i codici del file (servono a togliere quelli spariti)
        self.totali = totali
        self.errori = errori
        # le colonne in più del file (Marca, Modello…), nell'ordine del file: finiscono nei «campi» dell'articolo
        self.colonne = colonne or []


# colonne che non sono dati dell'articolo: «origine» la scrive il programma quando riscrive il file
_NON_COLONNE = {"origine"}


def _colonne_in_piu(titoli, usate):
    """Le colonne in più: tutte quelle con un titolo che non sono già un dato fisso. Indice → nome."""
    out, visti = {}, set()
    for i, t in enumerate(titoli):
        nome = nome_colonna(t)
        if i in usate or not nome or nome.lower() in _NON_COLONNE:
            continue
        k = chiave_confronto(nome)
        if k not in visti:
            visti.add(k)
            out[i] = nome
    return out


def _campi_riga(colonne, cella):
    """Le colonne in più di una riga, in testo «Nome: valore» (le vuote non si scrivono)."""
    return scrivi_campi([Campo(n, cella(i).strip()) for i, n in colonne.items() if cella(i).strip()])


def leggi_listino(dati, nome_file, esistenti, origine=ORIGINE_LISTINO):
    """Legge il file in base all'estensione. esistenti = articoli attuali per codice; origine = di quale listino
    sono gli articoli (il principale o uno in più)."""
    nome = nome_file.lower()
    if nome.endswith(".xlsx"):
        return leggi_xlsx(dati, esistenti, origine)
    if nome.endswith(".csv"):
        return leggi_csv(dati, esistenti, origine)
    return LetturaListino([], set(), 0, [T("Estensione non riconosciuta (serve .xlsx o .csv)")])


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


def _componi(codice, e, descrizione, listino, rivenditore, ean, pagina, giacenza, origine=ORIGINE_LISTINO, campi=""):
    return Articolo(campi=campi,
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
            return LetturaListino([], set(), 0, [T("File XLSX non valido: foglio principale non trovato")])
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
        return LetturaListino([], set(), 0, [T("Il foglio di calcolo non si legge: controlla che sia un file .xlsx")])
    if not righe:
        return LetturaListino([], set(), 0, [T("Foglio vuoto")])

    titoli = righe[0]
    intestazione = [h.lower().strip() for h in titoli]

    def indice(nomi):
        for n in nomi:
            if n in intestazione:
                return intestazione.index(n)
        return -1

    # prima i nomi italiani (quelli del file scritto da tk-clienti e dal telefono), poi quelli delle altre lingue
    i_codice = indice(["codice", "code", "sku", "item code", "référence", "reference", "réf.", "código", "codigo",
                       "referencia", "артикул", "код", "编码", "货号", "产品编码"])
    i_descr = indice(["descrizione", "denominazione", "description", "désignation", "descripción", "descripcion",
                      "name", "описание", "наименование", "название", "描述", "名称", "品名"])
    i_listino = indice(["prezzo_listino", "listino", "prezzo listino", "listino €", "listino euro", "prezzo",
                        "list price", "price", "prix public", "prix", "precio de tarifa", "precio", "tarifa",
                        "цена по прайсу", "цена", "标价", "价格", "单价"])
    i_riv = indice(["prezzo_rivenditore", "rivenditore", "prezzo rivenditore", "netto", "reseller price",
                    "trade price", "net price", "prix revendeur", "prix net", "precio de distribuidor", "precio neto",
                    "цена для дилера", "оптовая цена", "经销价", "批发价"])
    i_ean = indice(["ean13", "ean", "barcode", "code-barres", "código de barras", "штрихкод", "条形码", "条码"])
    i_pag = indice(["pagina", "pagina_catalogo", "pagina catalogo", "pag.", "page", "página", "страница", "页码"])
    i_gia = indice(["giacenza", "stock", "qta", "quantita", "quantity", "qty", "quantité", "existencias", "cantidad",
                    "остаток", "количество", "库存", "库存量", "数量"])
    if i_codice < 0:
        return LetturaListino([], set(), len(righe) - 1, [T("Colonna 'codice' non trovata nell'intestazione")])
    colonne = _colonne_in_piu(titoli, {i_codice, i_descr, i_listino, i_riv, i_ean, i_pag, i_gia})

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
            origine, _campi_riga(colonne, lambda i, r=r: cella(r, i)))
    return LetturaListino(list(per_codice.values()), visti, len(righe) - 1, [], list(colonne.values()))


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
    intestazione, totali, colonne = None, 0, {}
    for n, grezza in enumerate(re.split(r"\r\n|\r|\n", testo)):
        riga = grezza.strip()
        if not riga:
            continue
        campi = _campi_csv(riga, ";" if ";" in riga else ",")
        if intestazione is None:
            intestazione = [c.strip().lower() for c in campi]
            colonne = _colonne_in_piu(campi, {intestazione.index(n) if n in intestazione else -1 for n in (
                "codice", "descrizione", "prezzo_listino", "prezzo_rivenditore", "ean13", "pagina", "giacenza")})
            continue
        totali += 1

        def cella(nome, h=intestazione, campi=campi):
            i = h.index(nome) if nome in h else -1
            return "" if i < 0 or i >= len(campi) else campi[i]

        codice = cella("codice").strip()
        if not codice:
            errori.append(T("Riga {0}: codice mancante", n + 1))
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
            _numero(cella("giacenza"), e.giacenza if e else 0.0), origine,
            _campi_riga(colonne, lambda i, campi=campi: campi[i] if i < len(campi) else ""))
    return LetturaListino(list(per_codice.values()), visti, totali, errori, list(colonne.values()))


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

    # le colonne in più degli articoli (Marca, Modello…) dopo quelle fisse, nell'ordine in cui si incontrano
    colonne, campi_di = {}, []
    for a in articoli:
        c = leggi_campi(a.campi)
        campi_di.append(c)
        for x in c:
            colonne.setdefault(chiave_confronto(x.nome), x.nome)
    fissi = ["codice", "descrizione", "prezzo_listino", "prezzo_rivenditore", "ean13", "pagina", "giacenza", "origine"]
    b.append('<row r="1">')
    for i, t in enumerate(fissi + list(colonne.values())):
        testo(i, 1, t)
    b.append("</row>")
    chiavi = list(colonne)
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
        # Excel vuole le celle di una riga in ordine di colonna
        celle = sorted(((chiavi.index(chiave_confronto(c.nome)), c.valore) for c in campi_di[i] if c.valore),
                       key=lambda x: x[0])
        for j, v in celle:
            testo(len(fissi) + j, r, v)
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
    giacenza | origine, poi le colonne in più degli articoli (Marca, Modello…)"""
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
                     f"{a.ean13}|{'' if a.pagina is None else a.pagina}|{double_java(a.giacenza)}|{a.origine}"
                     # le colonne in più solo se ci sono: per chi non le ha l'impronta resta quella di prima
                     f"{'|' + a.campi if a.campi else ''}\n")
    return hashlib.sha256("".join(parti).encode("utf-8")).hexdigest()
