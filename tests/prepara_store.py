"""Per la prova del pacchetto Store: i dati di chi usava tk-clienti scaricato dal sito e un finto tk-note del sito.

    python tests/prepara_store.py <cartella Dati del sito> <cartella della prova>"""
import json
import os
import sys

DATI, PROVA = sys.argv[1], sys.argv[2]
os.environ.update(TKCLIENTI_DATA=DATI, TKCLIENTI_LINGUA="it", QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.makedirs(DATI, exist_ok=True)
from tkclienti import demo, tk_coppia  # noqa: E402
from tkclienti.app import apri_archivio  # noqa: E402
from tkclienti.impostazioni import Impostazioni  # noqa: E402
from tkclienti.util import Settings  # noqa: E402

imp = Impostazioni(Settings())
demo.riempi(apri_archivio(), imp)
imp.setValue("welcome_ok", True)
finto = os.path.join(PROVA, "tk-note-finto", "run.py")
os.makedirs(os.path.dirname(finto), exist_ok=True)
with open(finto, "w", encoding="utf-8") as fh:
    fh.write(f"open({os.path.join(PROVA, 'tk-note-aperto.txt')!r}, 'w').close()\n")
with open(os.path.join(tk_coppia.cartella(), "tk-note.json"), "w", encoding="utf-8") as fh:
    json.dump({"slug": "tk-note", "versione": "1.7.1", "comando": [sys.executable, finto], "pid": 0, "vivo": 0}, fh)
print("pronto", DATI)
