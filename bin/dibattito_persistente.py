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
PERMESSI_FILE = os.path.join(QUI, "permessi.txt")    # strumenti/comandi che le due chat possono usare

# Memoria di CHAT-1/CHAT-2 LEGATA alla chat-3 (l'estensione) che lancia il dibattito.
# Claude Code espone l'id della chat-3 in CLAUDE_CODE_SESSION_ID: usiamo un file di
# memoria per ciascuna chat-3, così:
#  - stessa chat-3 (cambio argomento) -> stesso file -> le due chat RICORDANO;
#  - chat-3 nuova (riapri e rilanci la skill) -> file diverso -> due chat PULITE.
# Se l'id non c'è (lancio diretto/test), si usa un nome generico unico.
def _slug_sessione():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    if sid:
        # tengo solo caratteri sicuri per un nome file
        return "".join(c for c in sid if c.isalnum() or c in "-_")
    return "locale"

SESSIONI_FILE = os.path.join(QUI, f"sessioni-{_slug_sessione()}.json")
PORTA_BASE = 8777    # porta preferita; se occupata si prova la successiva
PORTA = PORTA_BASE   # porta effettiva scelta a runtime da avvia_server()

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

def leggi_permessi():
    """Legge gli strumenti/comandi attivi da permessi.txt (le righe non commentate).
    È l'utente a decidere cosa attivare (verde/giallo/rosso): il motore obbedisce e
    NON censura nulla. Se il file manca, default sicuro di sola lettura.
    Ritorna una lista di nomi-strumento per --allowedTools."""
    default = ["Read", "Glob", "Grep",
               "Bash(git log:*)", "Bash(git show:*)", "Bash(git diff:*)",
               "Bash(git status:*)", "Bash(git branch:*)", "Bash(git blame:*)"]
    try:
        voci = []
        with open(PERMESSI_FILE, encoding="utf-8") as f:
            for riga in f:
                r = riga.strip()
                if r and not r.startswith("#"):
                    # toglie eventuale commento inline dopo lo strumento
                    voci.append(r.split("#", 1)[0].strip())
        return [v for v in voci if v] or default
    except Exception:
        return default

PERMESSI = leggi_permessi()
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

# Ruoli SIMMETRICI (pari): entrambe propongono E criticano. Nessuna è incastrata
# nel ruolo del "difensore" che cede: si converge sull'argomento migliore, non sul
# ruolo più aggressivo. È il modello del "sistema a due chat" da cui nasce il progetto.
RUOLO_PARI = (
    "in un confronto alla pari con un'altra AI. Non hai un ruolo fisso di difesa o "
    "attacco: porti la TUA posizione migliore E allo stesso tempo cerchi i punti deboli "
    "di quella dell'altra. Cambi idea solo se davvero convinto da un argomento valido, "
    "non per cortesia; se resti convinto, tieni il punto e spiega perché. L'obiettivo "
    "non è vincere ma far emergere la risposta migliore. " + REGOLE)
SISTEMA_1 = PREFISSO_CONTESTO + "Sei CHAT-1, " + RUOLO_PARI
SISTEMA_2 = PREFISSO_CONTESTO + "Sei CHAT-2, " + RUOLO_PARI

stato = {"argomento": ARGOMENTO, "turni": [], "typing": None, "stato": "aperta", "verdetto": None}

def carica_sessioni():
    """Rilegge i session_id salvati da dibattiti precedenti. Così CHAT-1 e CHAT-2
    NON ripartono da zero a ogni lancio: vengono riprese con --resume e ricordano
    i dibattiti passati. Il processo può morire: la memoria vive nel file (e dentro
    Claude). Se il file non c'è o è illeggibile, si parte con chat nuove."""
    try:
        with open(SESSIONI_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def salva_sessioni():
    """Scrive su disco i session_id correnti, così sopravvivono alla morte del
    processo e il prossimo dibattito riprende le stesse chat."""
    try:
        with open(SESSIONI_FILE, "w", encoding="utf-8") as f:
            json.dump(sessioni, f, ensure_ascii=False)
    except Exception as e:
        print(f"[persistente] attenzione: non ho salvato le sessioni ({e})")

sessioni = carica_sessioni()  # ruolo -> session_id (ripreso dai dibattiti precedenti)

def salva():
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(stato, f, ensure_ascii=False)

def avvia_server():
    """Avvia il mini-server sulla prima porta libera a partire da PORTA_BASE.
    Se 8777 è occupata (es. un dibattito precedente non chiuso, o un altro
    programma dell'utente), prova 8778, 8779... senza uccidere nessun processo.
    Aggiorna la globale PORTA con quella effettivamente usata."""
    global PORTA
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=QUI)
    ultimo_errore = None
    for porta in range(PORTA_BASE, PORTA_BASE + 20):
        try:
            httpd = socketserver.TCPServer(("127.0.0.1", porta), handler)
            httpd.allow_reuse_address = True
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            PORTA = porta
            if porta != PORTA_BASE:
                print(f"[persistente] porta {PORTA_BASE} occupata, uso la {porta}.")
            return
        except OSError as e:
            ultimo_errore = e
            continue
    raise RuntimeError(f"Nessuna porta libera tra {PORTA_BASE} e {PORTA_BASE+19}: {ultimo_errore}")

def apri_popup(url):
    for exe in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]:
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=460,560", "--window-position=900,70"])
                return
            except Exception: pass
    webbrowser.open(url)

def costruisci_permessi():
    """Costruisce l'argomento --allowedTools dalla lista PERMESSI. Le due chat
    possono usare SOLO questi strumenti (lista bianca): tutto ciò che non è in
    lista è impossibile. --permission-mode dontAsk perché sono automatiche (non
    c'è nessuno a confermare i prompt di permesso)."""
    if not PERMESSI:
        return ""
    tools = " ".join(f'"{t}"' for t in PERMESSI)
    return f' --allowedTools {tools} --permission-mode dontAsk'

def chiama(ruolo, sistema, messaggio):
    """Se la sessione del ruolo non esiste, la crea (e salva il session_id).
    Altrimenti la riprende con --resume. Ritorna (testo, session_id)."""
    permessi = costruisci_permessi()
    if ruolo in sessioni:
        cmd = f'claude --resume {sessioni[ruolo]} -p --output-format json{permessi}'
        prompt = messaggio
    else:
        cmd = f'claude -p --output-format json{permessi}'
        prompt = f"{sistema}\n\n{messaggio}"
    out = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
        timeout=120, shell=True, encoding="utf-8")
    try:
        data = json.loads(out.stdout)
        sessioni[ruolo] = data.get("session_id", sessioni.get(ruolo))
        salva_sessioni()  # persisto subito: il ricordo sopravvive alla morte del processo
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

    # NIENTE giudice interno: il giudice è la chat operativa (l'estensione), che
    # legge dibattito.json e dà il verdetto nella conversazione con l'utente.
    # Aprire qui una terza sessione `claude -p` sprecava token per un verdetto poi
    # ignorato dalla skill. Il motore si limita a chiudere e tenere viva la finestra.
    stato["typing"] = None; stato["stato"] = "chiusa"; salva()
    print(f"\n[persistente] dibattito chiuso. Il verdetto lo dà la chat operativa.")
    print(f"[persistente] sessioni vive: {sessioni}")
    print("[persistente] finestra attiva. Ctrl+C per chiudere.")
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\n[persistente] chiuso.")

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n[persistente] interrotto.")
