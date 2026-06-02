# DIBATTITO PERSISTENTE — le tre chat sono SESSIONI VERE che restano vive.
# Usa `claude --resume <session_id>` (verificato: mantiene la memoria anche in -p).
#
# Differenza dalle versioni precedenti: ogni chat (1, 2, 3) nasce UNA volta,
# salviamo il suo session_id, e nei turni successivi la RIPRENDIAMO. Cosi':
# - il contesto si carica una volta sola (non si ri-passa la storia intera)
# - ogni chat RICORDA i turni precedenti (e i dibattiti precedenti)
# - le chat diventano personalita' persistenti, non usa-e-getta
#
# Output live in dibattito.json (la pagina dibattito.html lo mostra).

import os, json, subprocess, threading, http.server, socketserver, functools, time, webbrowser
from datetime import datetime

QUI = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(QUI, "dibattito.json")
HTML_FILE = os.path.join(QUI, "dibattito.html")
HANDOFF_FILE = os.path.join(QUI, "handoff.txt")     # contesto handoff (scenario resume)
ARGOMENTO_FILE = os.path.join(QUI, "argomento.txt")  # argomento scritto a mano
PORTA = 8777

# Default usato SOLO se nessuno dei due file esiste (es. lancio diretto per test).
ARGOMENTO_DEFAULT = (
    "Nel Pattern Creator, i pronostici multi-motore (A+S=579, A+S+C=32) vanno "
    "mostrati come UNA voce 'Multi-sistema' o separati in due? A+S+C ha solo 32 "
    "campioni; la semplicità UX è la metrica di successo; ma 3 motori concordi è "
    "un segnale più forte."
)

def leggi_contesto():
    """Decide l'argomento e l'eventuale contesto handoff leggendo i file scritti
    dalla skill. Precedenza: handoff.txt vince su argomento.txt. Se nessuno esiste,
    si parte sul default (lancio diretto / test). Il motore NON legge mai HANDOFF.md
    da sé: l'handoff entra solo se la skill ha scritto handoff.txt (post /handoff:resume).
    Ritorna (argomento, contesto_handoff_o_None)."""
    if os.path.exists(HANDOFF_FILE):
        with open(HANDOFF_FILE, encoding="utf-8") as f:
            testo = f.read().strip()
        if testo:
            # In modalità handoff l'argomento del dibattito È il contenuto dell'handoff.
            return testo, testo
    if os.path.exists(ARGOMENTO_FILE):
        with open(ARGOMENTO_FILE, encoding="utf-8") as f:
            testo = f.read().strip()
        if testo:
            return testo, None
    return ARGOMENTO_DEFAULT, None

ARGOMENTO, CONTESTO_HANDOFF = leggi_contesto()
MAX_TURNI = 6

REGOLE = ("REGOLE: rispondi in 2-4 frasi nel merito. Alla fine, su riga a parte, "
    "il timbro [DISCUSSIONE APERTA] o [DISCUSSIONE CHIUSA], preceduto da 'Consideri "
    "questa discussione chiusa o aperta?'. Se l'altro ha proposto di chiudere e sei "
    "d'accordo, metti direttamente [DISCUSSIONE CHIUSA].")

# Se la skill ha caricato un handoff, lo anteponiamo ai prompt di sistema delle due
# chat (e del giudice, più sotto) così alla NASCITA conoscono già il contesto progetto.
# Senza handoff, PREFISSO_CONTESTO è vuoto e tutto resta identico a prima.
PREFISSO_CONTESTO = (
    "CONTESTO DEL PROGETTO (handoff caricato dall'utente, leggilo e tienine conto "
    "in tutto il dibattito):\n\n" + CONTESTO_HANDOFF + "\n\n---\n\n"
) if CONTESTO_HANDOFF else ""

SISTEMA_1 = (PREFISSO_CONTESTO +
    "Sei CHAT-1, ruolo PROPOSITIVO in un dibattito. Sostieni una posizione, "
    "ma cambi idea se l'altro porta argomenti validi. " + REGOLE)
SISTEMA_2 = (PREFISSO_CONTESTO +
    "Sei CHAT-2, AVVOCATO DEL DIAVOLO in un dibattito. Cerchi i punti deboli, "
    "ma se l'altro ha ragione lo riconosci. " + REGOLE)

stato = {"argomento": ARGOMENTO, "turni": [], "typing": None, "stato": "aperta", "verdetto": None}
sessioni = {}  # ruolo -> session_id

def salva():
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(stato, f, ensure_ascii=False)

def avvia_server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=QUI)
    httpd = socketserver.TCPServer(("127.0.0.1", PORTA), handler)
    httpd.allow_reuse_address = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

def apri_popup(url):
    for exe in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]:
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=460,740", "--window-position=900,70"])
                return
            except Exception: pass
    webbrowser.open(url)

def chiama(ruolo, sistema, messaggio):
    """Se la sessione del ruolo non esiste, la crea (e salva il session_id).
    Altrimenti la riprende con --resume. Ritorna (testo, session_id)."""
    if ruolo in sessioni:
        cmd = f'claude --resume {sessioni[ruolo]} -p --output-format json'
        prompt = messaggio
    else:
        cmd = 'claude -p --output-format json'
        prompt = f"{sistema}\n\n{messaggio}"
    out = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
        timeout=120, shell=True, encoding="utf-8")
    try:
        data = json.loads(out.stdout)
        sessioni[ruolo] = data.get("session_id", sessioni.get(ruolo))
        return data.get("result", "").strip(), sessioni[ruolo]
    except Exception:
        return out.stdout.strip() or f"(errore: {out.stderr[:150]})", sessioni.get(ruolo)

def timbro(t):
    return "[DISCUSSIONE CHIUSA]" if "[DISCUSSIONE CHIUSA]" in t else ("[DISCUSSIONE APERTA]" if "[DISCUSSIONE APERTA]" in t else "")
def pulisci(t):
    return t.replace("[DISCUSSIONE CHIUSA]","").replace("[DISCUSSIONE APERTA]","").strip()

def main():
    stato.update({"turni": [], "typing": None, "stato": "aperta", "verdetto": None}); salva()
    avvia_server(); time.sleep(0.3)
    apri_popup(f"http://localhost:{PORTA}/dibattito.html")
    print("[persistente] finestrella aperta. Inizio dibattito (chat persistenti)...\n")

    ultimo = f"ARGOMENTO DEL DIBATTITO:\n{ARGOMENTO}\n\nApri tu il dibattito col tuo primo intervento."
    ruoli = [("c1", SISTEMA_1), ("c2", SISTEMA_2)]
    chiuso = False
    for i in range(MAX_TURNI):
        lato, sistema = ruoli[i % 2]
        stato["typing"] = lato; salva()
        print(f"--- turno {i+1}: {lato} ({datetime.now():%H:%M:%S})")
        risposta, sid = chiama(lato, sistema, ultimo)
        tb = timbro(risposta)
        stato["turni"].append({"lato": lato, "testo": pulisci(risposta), "timbro": tb})
        stato["typing"] = None
        if "CHIUSA" in tb: stato["stato"] = "chiusa"; chiuso = True
        salva()
        print(f"{lato}: {pulisci(risposta)[:110]}...\n")
        # all'altro passo SOLO l'ultimo messaggio (lui ricorda gia' il resto)
        ultimo = f"L'altro ha appena detto:\n\n{risposta}\n\nRibatti (col timbro finale)."
        if chiuso: break

    # CHAT-3 giudice (persistente anche lei): risponde alla DOMANDA iniziale
    stato["typing"] = "giudice"; salva()
    storia = "\n\n".join(f"{'CHAT-1' if t['lato']=='c1' else 'CHAT-2'}: {t['testo']}" for t in stato["turni"])
    prompt_g = (
        PREFISSO_CONTESTO +
        "Sei un consulente. Quello sotto NON è un dialogo tra due persone: è il "
        "ragionamento di UNA persona (l'utente) che si è contraddetta esplorando il "
        "problema. Ignora i nomi CHAT-1/CHAT-2. RISPONDI DIRETTAMENTE ALLA DOMANDA "
        "INIZIALE, in 4-6 frasi, parlando all'utente in seconda persona. NON commentare "
        "il percorso ('hai esplorato bene'...), NON citare le chat. Puoi anche dissentire "
        "da dove il ragionamento è approdato.\n\n"
        f"DOMANDA INIZIALE:\n{ARGOMENTO}\n\nRAGIONAMENTO (materiale):\n{storia}\n\nLa tua risposta:"
    )
    verdetto, _ = chiama("giudice", "", prompt_g)
    stato["typing"] = None; stato["verdetto"] = verdetto; salva()
    print(f"\n⚖️  VERDETTO:\n{verdetto}\n")
    print(f"[persistente] sessioni vive: {sessioni}")
    print("[persistente] finestra attiva. Ctrl+C per chiudere.")
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\n[persistente] chiuso.")

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n[persistente] interrotto.")
