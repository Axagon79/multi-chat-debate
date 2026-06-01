# TEST CAMPANELLO — verifica se uno script Python può "sentire" quando un file cambia.
# Scopo: prova minima per l'idea multi-chat. Sorveglia PONTE.md; ogni volta che
# il file cambia (qualcuno ci scrive), stampa l'ora e il nuovo contenuto.
# Se questo funziona, il "campanello" esiste e l'idea ha le gambe.
#
# Uso: python campanello.py
# Poi, da un'altra finestra, modifica PONTE.md e salva → qui deve comparire una riga.
# Stop: Ctrl+C.

import os
import time
from datetime import datetime

PONTE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PONTE.md")

# Se il file non esiste, lo creo vuoto così c'è qualcosa da sorvegliare.
if not os.path.exists(PONTE):
    with open(PONTE, "w", encoding="utf-8") as f:
        f.write("(file ponte vuoto - scrivi qui da un'altra finestra)\n")
    print(f"[campanello] creato {PONTE}")

print(f"[campanello] sorveglio: {PONTE}")
print("[campanello] modifica e salva PONTE.md da un'altra finestra per testare. Ctrl+C per uscire.\n")

ultimo_mtime = os.path.getmtime(PONTE)

try:
    while True:
        time.sleep(1)  # controlla una volta al secondo
        mtime = os.path.getmtime(PONTE)
        if mtime != ultimo_mtime:
            ultimo_mtime = mtime
            ora = datetime.now().strftime("%H:%M:%S")
            with open(PONTE, "r", encoding="utf-8") as f:
                contenuto = f.read().strip()
            print(f"🔔 [{ora}] CAMPANELLO! Il file e' cambiato. Nuovo contenuto:")
            print(f"    {contenuto}\n")
except KeyboardInterrupt:
    print("\n[campanello] fermato dall'utente. Test concluso.")
