# DIBATTITO LIVE — come dibattito.py, ma scrive uno stato JSON che una pagina
# HTML (dibattito.html) legge e mostra come una chat con bolle + animazione
# "sta scrivendo". La pagina si apre da sola nel browser.
#
# Uso: python dibattito_live.py
# La pagina dibattito.html va aperta nel browser (lo facciamo in automatico).

import os, json, subprocess, webbrowser, threading, http.server, socketserver, functools, time
from datetime import datetime

QUI = os.path.dirname(os.path.abspath(__file__))
PORTA = 8777

def avvia_server():
    """Mini-server locale: serve la cartella su http://localhost:PORTA cosi'
    la pagina puo' fare fetch del JSON (file:// lo blocca)."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=QUI)
    httpd = socketserver.TCPServer(("127.0.0.1", PORTA), handler)
    httpd.allow_reuse_address = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
JSON_FILE = os.path.join(QUI, "dibattito.json")
HTML_FILE = os.path.join(QUI, "dibattito.html")

ARGOMENTO = (
    "Nel Pattern Creator, i pronostici di consenso multi-motore (A+S = 579, "
    "A+S+C = 32) vanno mostrati come UNA voce 'Multi-sistema' o separati in due? "
    "A+S+C ha solo 32 campioni; la semplicità UX è la metrica di successo; ma 3 "
    "motori concordi è un segnale più forte."
)
MAX_TURNI = 6

RUOLO_PRO = ("Sei CHAT-1, ruolo PROPOSITIVO. Sostieni una posizione e cerchi la "
    "soluzione migliore, ma cambi idea se l'altro porta argomenti validi.")
RUOLO_SCETTICO = ("Sei CHAT-2, ruolo AVVOCATO DEL DIAVOLO. Metti in discussione, "
    "cerchi i punti deboli, ma se l'altro ha ragione lo riconosci.")
REGOLE = ("REGOLE:\n1. Rispondi in 2-4 frasi nel merito.\n"
    "2. Alla FINE scrivi su riga a parte il timbro [DISCUSSIONE APERTA] o [DISCUSSIONE CHIUSA].\n"
    "3. Prima del timbro chiedi: 'Consideri questa discussione chiusa o aperta?'\n"
    "4. Se l'altro ha proposto di chiudere e sei d'accordo, metti direttamente [DISCUSSIONE CHIUSA].\n"
    "5. Chiudi solo a convergenza reale.")

stato = {"argomento": ARGOMENTO, "turni": [], "typing": None, "stato": "aperta", "verdetto": None}

def apri_popup(url):
    """Apre l'URL come finestrella (450x720) in modalita' app di Chrome/Edge,
    cosi' non copre VS Code. Fallback: browser normale."""
    candidati = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for exe in candidati:
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=450,720",
                                  "--window-position=900,80"])
                return
            except Exception:
                pass
    webbrowser.open(url)  # fallback: pagina normale

def salva():
    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump(stato, f, ensure_ascii=False)

def estrai_timbro(testo):
    if "[DISCUSSIONE CHIUSA]" in testo: return "[DISCUSSIONE CHIUSA]"
    if "[DISCUSSIONE APERTA]" in testo: return "[DISCUSSIONE APERTA]"
    return ""

def pulisci(testo):
    # toglie le righe-timbro dal corpo (le mostriamo separate)
    return testo.replace("[DISCUSSIONE CHIUSA]", "").replace("[DISCUSSIONE APERTA]", "").strip()

def chiama_claude(ruolo, storia):
    prompt = (f"{ruolo}\n\n{REGOLE}\n\nARGOMENTO:\n{ARGOMENTO}\n\n"
        f"CONVERSAZIONE FINORA:\n{storia if storia else '(sei il primo a parlare)'}\n\n"
        "Scrivi il TUO prossimo intervento (col timbro finale).")
    out = subprocess.run("claude -p", input=prompt, capture_output=True, text=True,
        timeout=120, shell=True, encoding="utf-8")
    return out.stdout.strip() or "(nessuna risposta)"

def chiama_giudice(storia):
    """CHAT-3 (giudice indipendente). Tratta il dibattito come il pensiero UNICO
    dell'utente che si e' contraddetto, e RISPONDE ALLA DOMANDA INIZIALE."""
    prompt = (
        "Sei un consulente esperto. Quello che leggi sotto NON è un dialogo tra due "
        "persone: è il ragionamento di UNA SOLA persona (l'utente) che ha esplorato lo "
        "stesso problema da angolazioni diverse, contraddicendosi più volte mentre "
        "cercava la risposta. Ignora i nomi 'CHAT-1' e 'CHAT-2': sono solo il suo "
        "pensiero che oscilla.\n\n"
        "Il tuo compito: RISPONDERE DIRETTAMENTE ALLA DOMANDA INIZIALE qui sotto, "
        "usando quel ragionamento solo come materiale. NON commentare il percorso "
        "(vietato 'hai esplorato bene', 'la conclusione a cui siete arrivati'...). "
        "NON citare CHAT-1/CHAT-2. Dai la TUA risposta, diretta e motivata, come se "
        "l'utente ti avesse fatto solo la domanda iniziale. Puoi anche dissentire da "
        "dove il ragionamento è approdato, se secondo te la risposta giusta è un'altra. "
        "Parla all'utente in seconda persona, in 4-6 frase concrete.\n\n"
        f"DOMANDA INIZIALE (a cui devi rispondere):\n{ARGOMENTO}\n\n"
        f"RAGIONAMENTO DELL'UTENTE (materiale):\n{storia}\n\n"
        "La tua risposta diretta:"
    )
    out = subprocess.run("claude -p", input=prompt, capture_output=True, text=True,
        timeout=120, shell=True, encoding="utf-8")
    return out.stdout.strip() or "(nessun verdetto)"

def main():
    stato["turni"] = []; stato["typing"] = None; stato["stato"] = "aperta"; salva()
    # avvia il mini-server e apre la finestrella su http:// (fetch funziona).
    avvia_server()
    time.sleep(0.3)
    url = f"http://localhost:{PORTA}/dibattito.html"
    apri_popup(url)
    print(f"[live] server su {url} — finestrella aperta.\n[live] inizio...\n")

    storia = ""
    turni = [("c1", RUOLO_PRO), ("c2", RUOLO_SCETTICO)]
    for i in range(MAX_TURNI):
        lato, ruolo = turni[i % 2]
        stato["typing"] = lato; salva()  # mostra "sta scrivendo..."
        print(f"--- turno {i+1}: {lato} sta pensando... ({datetime.now():%H:%M:%S})")
        risposta = chiama_claude(ruolo, storia)
        timbro = estrai_timbro(risposta)
        stato["turni"].append({"lato": lato, "testo": pulisci(risposta), "timbro": timbro})
        stato["typing"] = None
        if "CHIUSA" in timbro: stato["stato"] = "chiusa"
        salva()
        storia += f"### {'CHAT-1' if lato=='c1' else 'CHAT-2'}\n{risposta}\n\n"
        print(f"{lato}: {pulisci(risposta)[:120]}...\n")
        if "CHIUSA" in timbro:
            print("✅ [live] DISCUSSIONE CHIUSA — chiamo il GIUDICE (Chat-3)...")
            break
    else:
        print("⏹ [live] max turni senza chiusura — chiamo comunque il GIUDICE.")

    # --- CHAT-3: il giudice legge tutto e risponde alla domanda iniziale ---
    stato["typing"] = "giudice"; salva()
    verdetto = chiama_giudice(storia)
    stato["typing"] = None
    stato["verdetto"] = verdetto
    salva()
    print(f"\n⚖️  VERDETTO DEL GIUDICE:\n{verdetto}\n")
    # tiene vivo il server per leggere il risultato (Ctrl+C per chiudere prima)
    print("[live] finestra attiva. Premi Ctrl+C per chiudere il server.")
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt:
        print("\n[live] chiuso.")

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n[live] interrotto.")
