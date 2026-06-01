# DIBATTITO A DUE — due Claude con ruoli diversi dibattono su un argomento,
# coi timbri [DISCUSSIONE APERTA] / [DISCUSSIONE CHIUSA] per gestire lo stop.
#
# Versione prototipo: un unico script che fa da campanello+orchestratore.
# Chiama Claude a turno con due ruoli (PRO e SCETTICO), scrive tutto in DIBATTITO.md,
# legge il timbro finale di ogni risposta e decide se continuare o chiudere.
#
# Protocollo timbri (deciso con l'utente):
# - ogni risposta finisce con [DISCUSSIONE APERTA] o [DISCUSSIONE CHIUSA]
#   + la domanda all'altro "consideri questa discussione chiusa o aperta?"
# - chi riceve una proposta di chiusura, se e' d'accordo, mette direttamente
#   [DISCUSSIONE CHIUSA] e basta (niente loop di conferme)
# - quando appare [DISCUSSIONE CHIUSA] -> stop, il risultato va al coordinatore
#
# Uso: python dibattito.py
# Stop manuale: Ctrl+C. Stop automatico: timbro CHIUSA o max turni.

import os
import subprocess
from datetime import datetime

QUI = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(QUI, "DIBATTITO.md")

# --- ARGOMENTO CONDIVISO (entrambe le chat partono da qui) ---
ARGOMENTO = (
    "Nel Pattern Creator, i pronostici di consenso multi-motore (A+S = 579, "
    "A+S+C = 32 pronostici) vanno mostrati all'utente come UNA voce sola "
    "'Multi-sistema', oppure separati in due voci ('2 sistemi' e '3 sistemi')? "
    "Considerare: A+S+C ha solo 32 campioni in 4 mesi; la semplicita' della UX e' "
    "la metrica di successo del prodotto; ma 3 motori concordi e' un segnale piu' forte."
)

MAX_TURNI = 6  # sicurezza anti-loop infinito

RUOLO_PRO = (
    "Sei CHAT-1, ruolo PROPOSITIVO. Sostieni una posizione e cerchi la soluzione "
    "migliore, ma sei aperto a cambiare idea se l'altro porta argomenti validi."
)
RUOLO_SCETTICO = (
    "Sei CHAT-2, ruolo AVVOCATO DEL DIAVOLO. Metti in discussione, cerchi i punti "
    "deboli, ma sei onesto: se l'altro ha ragione lo riconosci."
)

REGOLE = (
    "REGOLE DEL DIBATTITO (rispettale sempre):\n"
    "1. Rispondi in 2-4 frasi, concrete, nel merito.\n"
    "2. Alla FINE del tuo messaggio scrivi SEMPRE, su una riga a parte, il timbro: "
    "[DISCUSSIONE APERTA] oppure [DISCUSSIONE CHIUSA].\n"
    "3. Subito prima del timbro chiedi all'altro: 'Consideri questa discussione chiusa o aperta?'\n"
    "4. Se l'altro ha PROPOSTO di chiudere e sei d'accordo, metti direttamente "
    "[DISCUSSIONE CHIUSA] (non servono altre conferme).\n"
    "5. Chiudi solo quando avete davvero convergito su una conclusione condivisa."
)

def chiama_claude(ruolo, storia):
    prompt = (
        f"{ruolo}\n\n{REGOLE}\n\n"
        f"ARGOMENTO DEL DIBATTITO:\n{ARGOMENTO}\n\n"
        f"CONVERSAZIONE FINORA:\n{storia if storia else '(sei il primo a parlare)'}\n\n"
        "Scrivi il TUO prossimo intervento (col timbro finale)."
    )
    out = subprocess.run(
        "claude -p", input=prompt, capture_output=True, text=True,
        timeout=120, shell=True, encoding="utf-8"
    )
    return out.stdout.strip() or f"(nessuna risposta; err: {out.stderr.strip()[:200]})"

def main():
    # azzera il file e scrive l'argomento in testa
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(f"# DIBATTITO\n\n**Argomento:** {ARGOMENTO}\n\n---\n\n")
    print(f"[dibattito] argomento scritto in {FILE}\n[dibattito] inizio...\n")

    # Apre il file in VS Code: l'utente vede i turni comparire in DIRETTA
    # (VS Code ricarica da solo i file che cambiano sul disco).
    try:
        subprocess.run(f'code "{FILE}"', shell=True)
        print("[dibattito] aperto DIBATTITO.md in VS Code — guarda la diretta lì.\n")
    except Exception as e:
        print(f"[dibattito] (non sono riuscito ad aprire VS Code: {e})\n")

    storia = ""
    turni = [("CHAT-1 (PRO)", RUOLO_PRO), ("CHAT-2 (SCETTICO)", RUOLO_SCETTICO)]
    for i in range(MAX_TURNI):
        nome, ruolo = turni[i % 2]
        ora = datetime.now().strftime("%H:%M:%S")
        print(f"--- turno {i+1}: {nome} sta pensando... ({ora})")
        risposta = chiama_claude(ruolo, storia)
        blocco = f"### {nome}\n{risposta}\n\n"
        storia += blocco
        with open(FILE, "a", encoding="utf-8") as f:
            f.write(blocco)
        print(f"{nome}:\n{risposta}\n")
        if "[DISCUSSIONE CHIUSA]" in risposta:
            print("✅ [dibattito] DISCUSSIONE CHIUSA — convergenza raggiunta.")
            print("   Il risultato sarebbe ora passato alla Chat-3 (coordinatore).")
            return
    print("⏹ [dibattito] raggiunto max turni senza chiusura esplicita.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[dibattito] interrotto dall'utente.")
