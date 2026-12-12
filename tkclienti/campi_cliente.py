"""Gli altri dati del cliente, oltre a quelli fissi: per un'officina Vettura, Targa, Km; per altri settori quello che
serve, e se ne aggiungono altri a mano. Righe «Nome: valore» nel campo `campi` del cliente: viaggiano con la
sincronizzazione e con la rubrica della coppia (uguali alla cartella del cliente in tk-note).
Qui anche i settori: si sceglie al primo avvio e dice quali dati chiedere (gli stessi id di tk-note).
Porting di lib/dati/campi_cliente.dart: stesse regole."""
import re


class Campo:
    def __init__(self, nome, valore=""):
        self.nome, self.valore = nome, valore


def leggi_campi(testo):
    """«Targa: AB123CD\\nKm: 125.000» → [Campo('Targa','AB123CD'), Campo('Km','125.000')]."""
    l = []
    for r in (testo or "").split("\n"):
        if not r.strip():
            continue
        if ":" in r:
            k = r.index(":")
            l.append(Campo(r[:k].strip(), r[k + 1:].strip()))
        else:
            l.append(Campo(r.strip()))
    return l


def _pulito(s):
    return (s or "").replace("\n", " ").strip()


def _chiave(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def scrivi_campi(campi):
    """I campi in testo; i nomi vuoti si tolgono, i valori vuoti restano (il nome dice cosa chiedere)."""
    return "\n".join(f"{_pulito(c.nome).replace(':', ' ')}: {_pulito(c.valore)}" for c in campi if _pulito(c.nome))


def completa_campi(miei, arrivati):
    """I dati arrivati dall'altra app riempiono solo quello che qui manca o è vuoto."""
    l = leggi_campi(miei)
    for a in leggi_campi(arrivati):
        c = next((x for x in l if _chiave(x.nome) == _chiave(a.nome)), None)
        if c is None:
            l.append(Campo(a.nome, a.valore))
        elif not c.valore.strip():
            c.valore = a.valore
    return scrivi_campi(l)


def aggiorna_campi(miei, nuovi):
    """I valori nuovi (dall'accettazione: i km cambiano) sostituiscono quelli di prima; i vuoti non cancellano."""
    l = leggi_campi(miei)
    for n in nuovi:
        if not n.valore.strip():
            continue
        c = next((x for x in l if _chiave(x.nome) == _chiave(n.nome)), None)
        if c is None:
            l.append(Campo(n.nome, n.valore.strip()))
        else:
            c.valore = n.valore.strip()
    return scrivi_campi(l)


# ── le vetture del cliente (in generale gli oggetti su cui si lavora: vettura, caldaia, telefono…) ──
# Un cliente può averne più d'una: nel campo "campi" del cliente ogni vettura è un gruppo di righe «Nome: valore»,
# separato dagli altri da una riga vuota. Restano nascoste: si scelgono (o si aggiungono) nell'accettazione.
# Una vettura si riconosce dal primo valore scritto (la targa): stessa targa = stessa vettura, anche fra le due app.

def leggi_mezzi(testo):
    """«Targa: AB123CD\\nKm: 1\\n\\nTarga: CD456EF» → due vetture. Quelle senza nessun valore si tolgono."""
    import re
    l = []
    for blocco in re.split(r"\n\s*\n", (testo or "").replace("\r", "")):
        m = leggi_campi(blocco)
        if any(c.valore.strip() for c in m):
            l.append(m)
    return l


def scrivi_mezzi(mezzi):
    return "\n\n".join(scrivi_campi(m) for m in mezzi if any(c.valore.strip() for c in m))


def chiave_mezzo(m):
    """Il primo valore scritto, senza spazi, punti e trattini («AB 123 CD» = «ab123cd»)."""
    import re
    v = next((c.valore for c in m if c.valore.strip()), "")
    return re.sub(r"[\s.\-]", "", v.lower())


def nome_mezzo(m):
    """«AB123CD · Fiat Panda»: i primi due valori scritti."""
    return " · ".join([c.valore.strip() for c in m if c.valore.strip()][:2])


def unisci_mezzi(miei, arrivati, vince_arrivato):
    """Le vetture arrivate dall'altra app: quelle nuove si aggiungono; per quelle che ci sono già (stessa targa)
    vince_arrivato = i valori arrivati sostituiscono (più recenti), altrimenti riempiono solo i vuoti."""
    l = leggi_mezzi(miei)
    for a in leggi_mezzi(arrivati):
        i = next((k for k, m in enumerate(l) if chiave_mezzo(m) == chiave_mezzo(a)), -1)
        if i < 0:
            l.append(a)
        else:
            t = aggiorna_campi(scrivi_campi(l[i]), a) if vince_arrivato else completa_campi(scrivi_campi(l[i]), scrivi_campi(a))
            l[i] = leggi_campi(t)
    return scrivi_mezzi(l)


def salva_mezzo(testo, indice, nuovo):
    """L'accettazione salva la vettura: indice = quella scelta (i valori nuovi sostituiscono), None = nuova (se la
    targa c'è già, si aggiorna quella)."""
    l = leggi_mezzi(testo)
    i = indice if indice is not None and 0 <= indice < len(l) else -1
    if i < 0 and chiave_mezzo(nuovo):
        i = next((k for k, m in enumerate(l) if chiave_mezzo(m) == chiave_mezzo(nuovo)), -1)
    if i < 0:
        l.append([Campo(c.nome, c.valore.strip()) for c in nuovo])
    else:
        l[i] = leggi_campi(aggiorna_campi(scrivi_campi(l[i]), nuovo))
    return scrivi_mezzi(l)


def campi_compilati(testo):
    """I dati compilati (quelli vuoti non si mostrano)."""
    return [c for c in leggi_campi(testo) if c.valore.strip()]


# ── settori ──

class Settore:
    def __init__(self, id, nome, campi, icona="lavoro", titolo_dati="Altri dati"):
        self.id, self.nome, self.campi, self.icona, self.titolo_dati = id, nome, list(campi), icona, titolo_dati


# gli stessi settori dell'app tk-clienti (stessi id di tk-note), con i dati che servono per ogni cliente
SETTORI = [
    Settore("auto", "Officina e autoricambi", ["Targa", "Modello", "Km"], "auto", "Vettura"),
    Settore("moto", "Moto e scooter", ["Targa", "Modello", "Km"], "moto", "Moto"),
    Settore("gomme", "Gommista", ["Targa", "Modello", "Km", "Misura gomme"], "auto", "Vettura"),
    Settore("carrozzeria", "Carrozzeria", ["Targa", "Modello", "Colore"], "auto", "Vettura"),
    Settore("mezzi", "Mezzi pesanti e agricoli", ["Targa o matricola", "Modello", "Ore motore"], "camion", "Mezzo"),
    Settore("nautica", "Nautica", ["Nome barca", "Motore", "Ore motore"], "barca", "Barca"),
    Settore("bici", "Biciclette", ["Modello", "Telaio"], "bici", "Bici"),
    Settore("magazzino", "Magazzino e vendita ricambi", ["Settore di attività"], "magazzino"),
    Settore("edilizia", "Edilizia", ["Cantiere"], "edilizia"),
    Settore("idraulica", "Idraulica", ["Impianto"], "idraulica"),
    Settore("elettrico", "Impianti elettrici", ["Impianto"], "elettrico"),
    Settore("caldaie", "Caldaie e climatizzatori", ["Marca e modello", "Matricola"], "clima", "Impianto"),
    Settore("imbianchino", "Imbianchino e cartongesso", ["Locali"], "pittura"),
    Settore("falegname", "Falegnameria e serramenti", ["Misure"], "falegname"),
    Settore("giardino", "Giardinaggio", ["Superficie"], "verde"),
    Settore("pulizie", "Pulizie", ["Locali"], "pulizie"),
    Settore("traslochi", "Traslochi e trasporti", ["Mezzo"], "camion"),
    Settore("informatica", "Informatica", ["Dispositivo", "Numero di serie"], "pc", "Dispositivo"),
    Settore("telefoni", "Telefoni ed elettronica", ["Dispositivo", "IMEI o seriale"], "telefono", "Dispositivo"),
    Settore("elettrodomestici", "Elettrodomestici", ["Apparecchio", "Marca e modello", "Matricola"],
            "elettrodomestico", "Apparecchio"),
    Settore("alimentari", "Alimentari e forniture", ["Giorno di consegna"], "spesa"),
    Settore("ristorazione", "Ristorazione e catering", ["Evento"], "cibo"),
    Settore("estetica", "Parrucchiere ed estetica", ["Trattamento"], "estetica"),
    Settore("animali", "Animali (toelettatura, veterinario)", ["Nome", "Razza", "Peso"], "animali", "Animale"),
    Settore("noleggio", "Noleggio", ["Oggetto"], "noleggio"),
    Settore("generico", "Altro (nessun dato in più)", []),
]


def settore_da(id):
    """Il settore scelto; None = non ancora scelto."""
    if not id:
        return None
    return next((s for s in SETTORI if s.id == id), SETTORI[-1])


def campi_da_mostrare(campi, settore):
    """I dati di un cliente da mostrare nel modulo: i suoi, più quelli del settore che non ha ancora."""
    l = leggi_campi(campi)
    for n in (settore.campi if settore else []):
        if not any(_chiave(c.nome) == _chiave(n) for c in l):
            l.append(Campo(n))
    return l


def titolo_dati(settore):
    return settore.titolo_dati if settore else "Altri dati"
