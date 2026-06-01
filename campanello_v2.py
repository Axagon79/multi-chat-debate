# TEST CAMPANELLO v2 — il campanello non solo SENTE il file, ma CHIAMA Claude
# e ci fa rispondere. Prova che lo script puo' orchestrare una chat Claude da solo.
#
# Come funziona:
# - sorveglia PONTE.md
# - quando cambia E l'ultimo messaggio e' marcato [UTENTE], chiama `claude -p`
#   passandogli il contenuto e chiedendogli di rispondere
# - scrive la risposta di Claude nel file, marcata [CLAUDE]
# - cosi' non risponde alle proprie scritte (evita loop infinito)
#
# Uso: python campanello_v2.py
# Poi scrivi nel PONTE.md una riga che inizia con [UTENTE] e salva.
# Stop: Ctrl+C.

import os
import time
import subprocess
from datetime import datetime

QUI = os.path.dirname(os.path.abspath(__file__))
PONTE = os.path.join(QUI, "PONTE.md")

if not os.path.exists(PONTE):
    open(PONTE, "w", encoding="utf-8").close()

print(f"[campanello v2] sorveglio: {PONTE}")
print("[campanello v2] scrivi una riga che inizia con [UTENTE] nel file e salva.")
print("[campanello v2] Ctrl+C per uscire.\n")

ultimo_mtime = os.path.getmtime(PONTE)

def chiama_claude(messaggio):
    """Chiama claude passando il prompt via STDIN (cosi' non si spezza) e
    restituisce la risposta. UTF-8 forzato per gli accenti."""
    prompt = (
        "Sei una chat in un dibattito. Hai ricevuto questo messaggio da un interlocutore:\n\n"
        f"{messaggio}\n\n"
        "Rispondi in UNA frase breve e diretta, dando la TUA opinione nel merito "
        "(d'accordo o no, e perche'). Solo la frase, niente preamboli."
    )
    try:
        # Prompt via stdin (-p legge da stdin se non e' passato come arg).
        # shell=True per Windows (claude e' script npm). encoding utf-8 per accenti.
        out = subprocess.run(
            "claude -p",
            input=prompt,
            capture_output=True, text=True, timeout=120, shell=True,
            encoding="utf-8"
        )
        return out.stdout.strip() or f"(nessuna risposta; stderr: {out.stderr.strip()[:200]})"
    except Exception as e:
        return f"(errore chiamando claude: {e})"

try:
    while True:
        time.sleep(1)
        mtime = os.path.getmtime(PONTE)
        if mtime == ultimo_mtime:
            continue
        ultimo_mtime = mtime
        with open(PONTE, "r", encoding="utf-8") as f:
            righe = [r.strip() for r in f.readlines() if r.strip()]
        if not righe:
            continue
        ultima = righe[-1]
        ora = datetime.now().strftime("%H:%M:%S")
        # Reagisce solo se l'ultima riga e' dell'utente (non risponde a se stesso)
        if ultima.startswith("[UTENTE]"):
            print(f"🔔 [{ora}] sentito messaggio utente. Chiamo Claude...")
            risposta = chiama_claude(ultima)
            print(f"🤖 [{ora}] Claude risponde: {risposta}\n")
            with open(PONTE, "a", encoding="utf-8") as f:
                f.write(f"[CLAUDE] {risposta}\n")
            # aggiorno mtime per non riscattare sulla mia stessa scrittura
            ultimo_mtime = os.path.getmtime(PONTE)
        else:
            print(f"   [{ora}] file cambiato ma ultima riga non e' [UTENTE], ignoro.\n")
except KeyboardInterrupt:
    print("\n[campanello v2] fermato. Test concluso.")
