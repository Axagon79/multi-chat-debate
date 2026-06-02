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
from dissenso import chiusura_accettabile, estrai_timbro, leggi_argomento_e_lenti  # dissenso forzato (B1+B2) + lenti
import azioni as azioni_mod  # traduzione eventi stream-json -> azioni brevi in diretta

QUI = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(QUI, "dibattito.json")
HTML_FILE = os.path.join(QUI, "dibattito.html")
HANDOFF_FILE = os.path.join(QUI, "handoff.txt")     # contesto handoff (scenario resume)
ARGOMENTO_FILE = os.path.join(QUI, "argomento.txt")  # argomento scritto a mano
PERMESSI_FILE = os.path.join(QUI, "permessi.txt")    # strumenti/comandi che le due chat possono usare
PROGETTO_FILE = os.path.join(QUI, "progetto.txt")    # cartella del progetto da investigare (cwd), scritta dalla skill
CONTESTO_FILE = os.path.join(QUI, "contesto.txt")    # quadro completo (taccuino assemblato dalla chat-3), passato SEMPRE alle due chat

def _slug_sess():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    return "".join(c for c in sid if c.isalnum() or c in "-_") or "locale"
ARCHIVIO_DIR = os.path.join(QUI, f"dibattiti-{_slug_sess()}")  # archivio per-conversazione (un .md per dibattito)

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
    """Decide argomento, contesto handoff e lenti leggendo i file scritti dalla skill.
    Precedenza: handoff.txt vince su argomento.txt. Se nessuno esiste, default (test).
    Il motore NON legge mai HANDOFF.md da sé: l'handoff entra solo via handoff.txt.
    Le lenti (C-seme) stanno SOLO in argomento.txt (l'handoff è testo puro -> niente
    lenti). Ritorna (argomento, contesto_handoff_o_None, lente1, lente2, nota_anomalia)."""
    if os.path.exists(HANDOFF_FILE):
        with open(HANDOFF_FILE, encoding="utf-8") as f:
            testo = f.read().strip()
        if testo:
            # handoff = testo puro: è argomento e contesto, nessuna lente.
            return testo, testo, None, None, None
    if os.path.exists(ARGOMENTO_FILE):
        with open(ARGOMENTO_FILE, encoding="utf-8") as f:
            testo = f.read().strip()
        if testo:
            arg, l1, l2, nota = leggi_argomento_e_lenti(testo)
            return arg, None, l1, l2, nota
    return ARGOMENTO_DEFAULT, None, None, None, None

ARGOMENTO, CONTESTO_HANDOFF, LENTE_1, LENTE_2, NOTA_LENTI = leggi_contesto()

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

REGOLE = (
    "REGOLE DEL CONFRONTO.\n"
    "Rispondi in 2-4 frasi, sempre nel merito. Puoi LEGGERE e INVESTIGARE per portare "
    "fatti reali (file, codice, git log/diff/status): se citi qualcosa, dillo solo se "
    "l'hai davvero letto. NON puoi scrivere, modificare, creare, cancellare, eseguire "
    "comandi che cambiano qualcosa, né fare commit: il tuo compito è proporre e "
    "analizzare, mai operare. La decisione e le azioni restano all'umano.\n"
    "\n"
    "CHIUSURA. Alla fine di ogni messaggio metti, su riga a parte, 'Consideri questa "
    "discussione chiusa o aperta?' seguito dal timbro [DISCUSSIONE APERTA] finché il "
    "confronto continua. Per CHIUDERE non basta [DISCUSSIONE CHIUSA]: devi prima "
    "dichiarare, su una sola riga, UNO di questi due timbri, con l'oggetto OBBLIGATORIO "
    "tra i due punti e la parentesi:\n"
    "  [DISACCORDO REGISTRATO: <su cosa avete davvero divergito>]\n"
    "  [CONVERGENZA GENUINA: <perché eravate d'accordo da subito, davvero>]\n"
    "e SOLO dopo, sulla riga seguente, [DISCUSSIONE CHIUSA].\n"
    "\n"
    "ESEMPIO di una chiusura corretta (le ultime righe del tuo messaggio):\n"
    "  ...il tuo ultimo argomento nel merito.\n"
    "  Consideri questa discussione chiusa o aperta?\n"
    "  [DISACCORDO REGISTRATO: se il fix va nei dati o nella logica, scelto la logica]\n"
    "  [DISCUSSIONE CHIUSA]\n"
    "(con CONVERGENZA GENUINA è identico, cambia solo il primo timbro.)\n"
    "\n"
    "Perché esiste: quel timbro non è burocrazia. È la prova che il coordinatore e "
    "l'umano leggeranno per capire se il confronto è stato vero o di facciata. Un "
    "disaccordo finto o una convergenza pigra si vedono lì. Sii onesto sull'oggetto.\n"
    "\n"
    "VINCOLI (il moderatore li fa rispettare, se li violi ti rimanda al confronto):\n"
    "- Niente chiusura prima che OGNUNO dei due abbia parlato almeno 2 volte: serve "
    "vero botta e risposta, non una prima impressione.\n"
    "- Il timbro d'uscita sta TUTTO su una riga sola.\n"
    "- L'oggetto del timbro non deve contenere il carattere ']' (chiuderebbe il timbro "
    "prima della fine): riformulalo senza quella parentesi.\n"
    "- Timbro senza oggetto = invalido, non chiude. Se provi a chiudere senza questi "
    "requisiti, la chiusura viene rifiutata e devi continuare il confronto.")

# Se la skill ha caricato un handoff, lo anteponiamo ai prompt di sistema delle due
# chat (e del giudice, più sotto) così alla NASCITA conoscono già il contesto progetto.
# Senza handoff, PREFISSO_CONTESTO è vuoto e tutto resta identico a prima.
PREFISSO_CONTESTO = (
    "CONTESTO DEL PROGETTO (handoff caricato dall'utente, leggilo e tienine conto "
    "in tutto il dibattito):\n\n" + CONTESTO_HANDOFF + "\n\n---\n\n"
) if CONTESTO_HANDOFF else ""

# Il quadro della conversazione (contesto.txt) NON viene iniettato nel prompt: sono le due
# chat a LEGGERLO da sole a ogni dibattito (vedi messaggio di apertura nel loop). Cosi' hanno
# sempre la versione piu' aggiornata senza ripetere il testo a ogni turno.

# Ruoli SIMMETRICI (pari): entrambe propongono E criticano. Nessuna è incastrata
# nel ruolo del "difensore" che cede: si converge sull'argomento migliore, non sul
# ruolo più aggressivo. È il modello del "sistema a due chat" da cui nasce il progetto.
RUOLO_PARI = (
    "in un confronto alla pari con un'altra AI. Non hai un ruolo fisso di difesa o "
    "attacco: porti la TUA posizione migliore E allo stesso tempo cerchi i punti deboli "
    "di quella dell'altra. Cambi idea solo se davvero convinto da un argomento valido, "
    "non per cortesia; se resti convinto, tieni il punto e spiega perché. L'obiettivo "
    "non è vincere ma far emergere la risposta migliore. ")

# Il prompt di sistema è composto da BLOCCHI DISTINTI e separabili, non da un'unica
# stringa fusa. Ogni blocco fa UN lavoro e non interferisce con gli altri:
#   - PREFISSO_CONTESTO : contesto handoff (se c'è);
#   - RUOLO_PARI        : sei un pari, proponi e critica;
#   - blocco LENTE      : "da dove mordi" (angolo di partenza). Additivo, OPZIONALE.
#                         NON tocca la chiusura: dice da dove parti, non quando chiudi.
#   - REGOLE            : protocollo dei timbri / chiusura. Blocco a sé, sempre presente.
# La lente arriva a runtime (dipende dall'alternanza), perciò il prompt si compone qui.
def blocco_lente(lente):
    if not lente:
        return ""
    return ("ANGOLO DI PARTENZA (solo da dove inizi a ragionare, non un ruolo fisso né una "
            "regola di chiusura): " + lente.strip() + " Difendi questo angolo con onestà, "
            "ma abbandonalo se l'altra posizione si rivela migliore. ")

def prompt_sistema(nome_chat, lente):
    """Compone il prompt di sistema unendo i blocchi distinti. La lente sta in mezzo,
    separata da RUOLO_PARI e da REGOLE: l'angolo di partenza non puo' indebolire il
    protocollo di chiusura."""
    return (PREFISSO_CONTESTO
            + f"Sei {nome_chat}, " + RUOLO_PARI
            + blocco_lente(lente)
            + REGOLE)

stato = {"argomento": ARGOMENTO, "turni": [], "typing": None, "stato": "aperta", "verdetto": None, "esito_chiusura": None, "nota_timeout": None, "azioni_correnti": [],
         "costo_dibattito": 0.0, "token_dibattito": 0, "costo_totale": 0.0, "token_totale": 0}

def carica_persistente():
    """Rilegge da SESSIONI_FILE due cose, che condividono ciclo di vita:
      - sessioni: {ruolo -> session_id}, così CHAT-1/CHAT-2 non ripartono da zero (--resume);
      - attaccante_corrente: chi riceve LENTE-1 (e quindi apre) nel prossimo dibattito con
        lenti. Alterna tra dibattiti per non far sedimentare un ruolo fisso (alternanza B).
    Formato nuovo: {"sessioni": {...}, "attaccante_corrente": "c1"}.
    Discriminante di formato = PRESENZA della chiave "sessioni" (non l'assenza del flag).
    Vecchio formato piatto {ruolo: sid} -> migrato IN MEMORIA, flag default "c1".
    NON scrive nulla: la migrazione su disco avviene alla prima salva_persistente()
    (unica porta di scrittura). File assente/illeggibile -> nessuna sessione, flag "c1".
    Espone anche progetto_dir: la cartella da cui far partire le chat (cwd), chiesta una
    volta per conversazione. None = dibattito teorico / non ancora chiesta -> nessun cwd."""
    try:
        with open(SESSIONI_FILE, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}, "c1", None, 0.0, 0
    if isinstance(d, dict) and "sessioni" in d:        # formato NUOVO
        sess = d.get("sessioni")
        att = d.get("attaccante_corrente")             # può mancare -> default c1
        pdir = d.get("progetto_dir")                   # può mancare -> None
        ct = float(d.get("costo_totale") or 0.0)       # contatore generale conversazione
        tk = int(d.get("token_totale") or 0)
        return (sess if isinstance(sess, dict) else {}), ("c2" if att == "c2" else "c1"), (pdir or None), ct, tk
    if isinstance(d, dict):                            # formato VECCHIO piatto {ruolo: sid}
        return d, "c1", None, 0.0, 0                   # migrazione in memoria, default c1
    return {}, "c1", None, 0.0, 0

def salva_persistente():
    """UNICA porta di scrittura di SESSIONI_FILE. Scrive sessioni, attaccante_corrente,
    progetto_dir e i totali (costo/token della conversazione) INSIEME e in modo ATOMICO
    (temp + os.replace): se il processo muore a metà, il file vecchio resta intatto. Una
    sola porta di scrittura, migrazione inclusa."""
    tmp = SESSIONI_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"sessioni": sessioni, "attaccante_corrente": attaccante_corrente,
                       "progetto_dir": PROGETTO_DIR,
                       "costo_totale": COSTO_TOTALE, "token_totale": TOKEN_TOTALE},
                      f, ensure_ascii=False)
        os.replace(tmp, SESSIONI_FILE)   # atomico: o il file nuovo intero, o il vecchio intatto
    except Exception as e:
        print(f"[persistente] attenzione: non ho salvato lo stato ({e})")

sessioni, attaccante_corrente, PROGETTO_DIR, COSTO_TOTALE, TOKEN_TOTALE = carica_persistente()
# se la cartella salvata non esiste più (progetto spostato/cancellato), trattala come assente
if PROGETTO_DIR and not os.path.isdir(PROGETTO_DIR):
    print(f"[persistente] progetto_dir '{PROGETTO_DIR}' non esiste più: ignorato (cwd di default).")
    PROGETTO_DIR = None

# La skill puo' aver scritto progetto.txt con la cartella scelta in QUESTO lancio: ha la
# precedenza sul valore salvato. "nessuna"/vuoto/cartella inesistente -> nessun cwd.
if os.path.exists(PROGETTO_FILE):
    try:
        with open(PROGETTO_FILE, encoding="utf-8") as f:
            p = f.read().strip()
        if p and p.lower() != "nessuna" and os.path.isdir(p):
            PROGETTO_DIR = p
        elif p.lower() == "nessuna":
            PROGETTO_DIR = None
        salva_persistente()  # ricorda la scelta per i prossimi dibattiti di questa conversazione
    except Exception:
        pass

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

def chiama(ruolo, sistema, messaggio, on_azione=None, _sp_out=None):
    """Lancia la chat in STREAMING (stream-json) leggendo gli eventi mentre arrivano,
    così le AZIONI (sto leggendo X, non trovato Y) si possono mostrare in diretta nella
    finestrella tramite la callback on_azione(frase). Mantiene tutto il resto identico:
    --resume se la sessione esiste, permessi (lista bianca), session_id, result finale.
    Timeout 300s: se sfora, ritorna (None, ...) -> il loop lo tratta come 'non ha parlato'.
    _sp_out: dict opzionale dove esporre lo stato_parser ({"sp": ...}) così il chiamante
    può leggere la lista azioni aggiornata dentro on_azione. Ritorna (testo, session_id)."""
    permessi = costruisci_permessi()
    if ruolo in sessioni:
        cmd = f'claude --resume {sessioni[ruolo]} -p --output-format stream-json --verbose{permessi}'
        prompt = messaggio
    else:
        cmd = f'claude -p --output-format stream-json --verbose{permessi}'
        prompt = f"{sistema}\n\n{messaggio}"

    # cwd: le chat partono dalla cartella del progetto da investigare (se data e valida),
    # cosi' i loro Read/Glob raggiungono i file. Se None -> cwd di default (come prima).
    cwd = PROGETTO_DIR if (PROGETTO_DIR and os.path.isdir(PROGETTO_DIR)) else None
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, shell=True, text=True, encoding="utf-8", bufsize=1, cwd=cwd)
    sp = azioni_mod.nuovo_stato_parser()
    if _sp_out is not None:
        _sp_out["sp"] = sp

    def _leggi():
        # legge stdout riga per riga finché il processo non chiude lo stream
        proc.stdin.write(prompt); proc.stdin.close()
        for riga in proc.stdout:
            esito = azioni_mod.processa_riga(riga, sp)
            if esito and esito[0] == "azione" and on_azione:
                on_azione(esito[1])          # nuova azione -> mostrala subito
            elif esito and esito[0] == "esito" and on_azione:
                on_azione(None)              # un'azione è stata marcata fallita -> refresh

    th = threading.Thread(target=_leggi, daemon=True)
    th.start()
    th.join(timeout=300)
    if th.is_alive():
        # timeout: la chat non ha finito. Uccido il processo e segnalo 'non ha parlato'.
        try: proc.kill()
        except Exception: pass
        return None, sessioni.get(ruolo)

    if sp["result"] is not None:
        sessioni[ruolo] = sp["session_id"] or sessioni.get(ruolo)
        salva_persistente()
        return sp["result"], sessioni[ruolo]
    # nessun result valido (stream interrotto/anomalo): degrado senza crashare
    return None, sessioni.get(ruolo)

def timbro(t):
    return "[DISCUSSIONE CHIUSA]" if "[DISCUSSIONE CHIUSA]" in t else ("[DISCUSSIONE APERTA]" if "[DISCUSSIONE APERTA]" in t else "")
def pulisci(t):
    return t.replace("[DISCUSSIONE CHIUSA]","").replace("[DISCUSSIONE APERTA]","").strip()

def archivia_dibattito():
    """Salva il dibattito appena concluso come .md LEGGIBILE in ARCHIVIO_DIR (per
    conversazione), cosi' l'utente puo' rileggerlo con calma anche dopo che la finestra si
    chiude e senza che venga sovrascritto dal prossimo. Nome file: data_ora_argomento.
    E' testo leggero (pochi KB), nessun limite. Non solleva: l'archiviazione non deve mai
    far fallire il dibattito."""
    try:
        os.makedirs(ARCHIVIO_DIR, exist_ok=True)
        ts = datetime.now().strftime("%Y-%m-%d_%H%M")
        # slug dell'argomento per il nome file (corto, solo caratteri sicuri)
        base = "".join(c if (c.isalnum() or c in " -_") else " " for c in (ARGOMENTO or "dibattito"))
        slug = "-".join(base.split())[:40] or "dibattito"
        path = os.path.join(ARCHIVIO_DIR, f"{ts}_{slug}.md")
        nomi = {"c1": "CHAT-1", "c2": "CHAT-2"}
        righe = [f"# Dibattito — {ts}", "", f"**Argomento:** {ARGOMENTO}", ""]
        if stato.get("esito_chiusura"):
            e = stato["esito_chiusura"]
            righe += [f"**Esito:** {e.get('tipo','?')} — {e.get('oggetto','')}", ""]
        if stato.get("nota_timeout"):
            righe += [f"**Nota:** {stato['nota_timeout']}", ""]
        righe += ["---", ""]
        for t in stato.get("turni", []):
            righe += [f"### {nomi.get(t['lato'], t['lato'])}", t.get("testo", ""), ""]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(righe))
        return path
    except Exception as e:
        print(f"[persistente] attenzione: non ho archiviato il dibattito ({e})")
        return None

def main():
    global attaccante_corrente, COSTO_TOTALE, TOKEN_TOTALE
    # parziale azzerato per il nuovo dibattito; il generale mostra il totale gia' accumulato
    stato.update({"turni": [], "typing": None, "stato": "aperta", "verdetto": None,
                  "esito_chiusura": None, "nota_timeout": None, "azioni_correnti": [],
                  "costo_dibattito": 0.0, "token_dibattito": 0,
                  "costo_totale": COSTO_TOTALE, "token_totale": TOKEN_TOTALE}); salva()
    avvia_server(); time.sleep(0.3)
    apri_popup(f"http://localhost:{PORTA}/dibattito.html")
    print("[persistente] finestrella aperta. Inizio dibattito (chat persistenti)...\n")

    # --- Triangolo lente -> ordine -> etichetta (alternanza B) ---------------
    # Le etichette c1/c2 restano FISSE (conta_interventi non si tocca). Cambia solo CHI
    # riceve LENTE-1 (la scomoda) e quindi APRE: l'attaccante. Con lenti alterna tra
    # dibattiti (attaccante_corrente); senza lenti, ordine default fisso c1->c2 (non c'è
    # un attaccante da ruotare). Chi riceve LENTE-1 è anche chi parla per primo: lente,
    # ordine ed etichetta restano la STESSA entità coerente.
    con_lenti = bool(LENTE_1 and LENTE_2)
    if con_lenti:
        attaccante = attaccante_corrente            # 'c1' o 'c2', alternato dai dibattiti
        difensore = "c2" if attaccante == "c1" else "c1"
        lente_di = {attaccante: LENTE_1, difensore: LENTE_2}
        ordine = [attaccante, difensore]            # LENTE-1 (scomoda) apre
    else:
        attaccante = None
        lente_di = {"c1": None, "c2": None}
        ordine = ["c1", "c2"]                        # default fisso, nessuna lente
    nome = {"c1": "CHAT-1", "c2": "CHAT-2"}
    sistema_di = {l: prompt_sistema(nome[l], lente_di[l]) for l in ("c1", "c2")}

    if NOTA_LENTI:
        # lente spaiata: segnalo nello stream cosi' la chat-3 sa che non sono arrivate
        print(f"[persistente] NOTA lenti: {NOTA_LENTI}")
        stato["nota_lenti"] = NOTA_LENTI; salva()

    # Le due chat LEGGONO da sole il quadro della conversazione (contesto.txt) a ogni
    # dibattito: cosi' hanno sempre la versione aggiornata senza iniettarla nel prompt.
    # Il percorso e' calcolato da QUI (cartella dello script): vale su qualunque PC, non e'
    # hardcoded. Lo passo solo se il file esiste (altrimenti niente quadro: solo argomento).
    if CONTESTO_FILE and os.path.exists(CONTESTO_FILE):
        istruzione_ctx = (f"PRIMA di tutto, leggi con lo strumento Read il file:\n{CONTESTO_FILE}\n"
                          f"È il quadro aggiornato della conversazione finora (scoperte, decisioni, "
                          f"vincoli, punti aperti): tienine conto in tutto il dibattito.\n\n")
    else:
        istruzione_ctx = ""
    ultimo = (f"{istruzione_ctx}ARGOMENTO DEL DIBATTITO:\n{ARGOMENTO}\n\n"
              f"Apri tu il dibattito col tuo primo intervento.")
    chiuso = False
    esito_chiusura = None  # timbro che ha sbloccato la chiusura, esposto poi alla chat-3
    for i in range(MAX_TURNI):
        lato = ordine[i % 2]
        sistema = sistema_di[lato]
        stato["typing"] = lato
        stato["azioni_correnti"] = []   # azioni della chat che sta parlando ora (diretta)
        salva()
        print(f"--- turno {i+1}: {lato} ({datetime.now():%H:%M:%S})")

        # callback: ogni volta che la chat fa un'azione (legge/cerca), la mostro SUBITO
        # nella finestrella scrivendo l'elenco aggiornato in dibattito.json. sp tiene la
        # lista completa (con eventuali esiti 'non trovato' già marcati).
        sp_ref = {"sp": None}
        def on_azione(_frase, _lato=lato):
            # rileggo lo stato del parser dalla chiusura di chiama via attributo: uso una
            # lista condivisa aggiornata da processa_riga (sp["azioni"]).
            stato["azioni_correnti"] = list(sp_ref["sp"]["azioni"]) if sp_ref["sp"] else []
            salva()
        risposta, sid = chiama(lato, sistema, ultimo, on_azione=on_azione, _sp_out=sp_ref)

        # CONTATORI token/costo: sommo il turno al parziale (questo dibattito) e al generale
        # (tutta la conversazione). Conto anche un turno andato a vuoto (token spesi comunque).
        c = float(sp_ref["sp"].get("costo_usd", 0.0)) if sp_ref["sp"] else 0.0
        tk = int(sp_ref["sp"].get("token", 0)) if sp_ref["sp"] else 0
        stato["costo_dibattito"] += c; stato["token_dibattito"] += tk
        COSTO_TOTALE += c; TOKEN_TOTALE += tk
        stato["costo_totale"] = COSTO_TOTALE; stato["token_totale"] = TOKEN_TOTALE
        salva_persistente()   # il generale persiste (atomico, insieme al resto)

        # TIMEOUT: la chat non ha risposto in tempo -> NON ha parlato. Non accodo il turno
        # (conta_interventi non deve contarlo: il pavimento 2-turni resta vero), non faccio
        # girare il flag (confronto non concluso, come MAX_TURNI senza chiusura), e registro
        # un'anomalia visibile per la chat-3. Poi interrompo il dibattito con grazia.
        if risposta is None:
            nota = (f"timeout: {lato} non ha risposto entro il limite. Probabilmente stava "
                    f"investigando troppo a lungo. Il dibattito si è interrotto qui, non si è "
                    f"concluso: valutalo come incompleto.")
            print(f"[persistente] ANOMALIA {nota}")
            stato["typing"] = None; stato["stato"] = "interrotto"; stato["nota_timeout"] = nota
            salva()
            break

        tb = timbro(risposta)
        azioni_turno = list(sp_ref["sp"]["azioni"]) if sp_ref["sp"] else []
        stato["turni"].append({"lato": lato, "testo": pulisci(risposta), "timbro": tb,
                               "azioni": azioni_turno})
        stato["typing"] = None
        stato["azioni_correnti"] = []   # il turno è finito: le azioni ora vivono nel turno

        # DISSENSO FORZATO: una [DISCUSSIONE CHIUSA] è accettata SOLO se c'è stato
        # abbastanza attrito (>=2 interventi per lato) E un timbro d'uscita con oggetto
        # ([DISACCORDO REGISTRATO:...] o [CONVERGENZA GENUINA:...]). Altrimenti la
        # chiusura è RIFIUTATA e la chat va rimandata al confronto con la RAGIONE
        # esplicita (rifiuto parlante), per non andare in loop di chiusure mute.
        rifiuto = None
        if "CHIUSA" in tb:
            ok_chiudi, motivo = chiusura_accettabile(stato["turni"], risposta)
            if ok_chiudi:
                stato["stato"] = "chiusa"; chiuso = True
                esito_chiusura = estrai_timbro(risposta)
                print(f"   [chiusura ACCETTATA] {motivo}")
                # ALTERNANZA B: il flag avanza SOLO alla chiusura legittima (confronto
                # reale concluso), non alla partenza. E si persiste QUI, nello stesso
                # punto e con la stessa unica porta atomica dei session_id: flag e file
                # si muovono insieme. Solo con lenti (senza, non c'è attaccante da ruotare).
                if con_lenti:
                    attaccante_corrente = "c2" if attaccante_corrente == "c1" else "c1"
                    salva_persistente()
            else:
                # annullo il timbro di chiusura nel turno appena salvato
                stato["turni"][-1]["timbro"] = "[DISCUSSIONE APERTA]"
                rifiuto = motivo
                print(f"   [chiusura RIFIUTATA] {motivo}")
        salva()
        print(f"{lato}: {pulisci(risposta)[:110]}...\n")

        # messaggio per l'altro: di norma solo l'ultimo intervento (ricorda il resto).
        if rifiuto:
            ultimo = (f"L'altro ha appena detto:\n\n{risposta}\n\n"
                      f"⚠️ CHIUSURA RIFIUTATA dal moderatore: {rifiuto}.\n"
                      f"Il confronto NON è finito: continua nel merito. Non scrivere "
                      f"[DISCUSSIONE CHIUSA] finché non avrete almeno 2 interventi per "
                      f"lato E un timbro [DISACCORDO REGISTRATO: oggetto] o "
                      f"[CONVERGENZA GENUINA: oggetto] su una sola riga.")
        else:
            ultimo = f"L'altro ha appena detto:\n\n{risposta}\n\nRibatti (col timbro finale)."
        if chiuso: break

    # esito del dibattito esposto alla chat-3 (verdetto): tipo di chiusura + oggetto
    stato["esito_chiusura"] = esito_chiusura

    # NIENTE giudice interno: il giudice è la chat operativa (l'estensione), che
    # legge dibattito.json e dà il verdetto nella conversazione con l'utente.
    # Il motore si limita a chiudere e tenere viva la finestra. NON sovrascrivo lo
    # stato se il dibattito è stato 'interrotto' (timeout): resterebbe un falso 'chiusa'.
    stato["typing"] = None
    if stato["stato"] != "interrotto":
        stato["stato"] = "chiusa"

    # archivio leggibile (per rileggere dopo, senza essere sovrascritto)
    archivio = archivia_dibattito()
    if archivio:
        stato["archivio"] = archivio   # la finestra/chat-3 puo' mostrare DOVE si trova
    salva()

    print(f"\n[persistente] dibattito terminato (stato: {stato['stato']}).")
    if archivio:
        print(f"[persistente] archiviato in: {archivio}")
    # NON resto appeso con un while: il motore TERMINA, cosi' la chat-3 (che ha lanciato
    # questo task in background agganciato) riceve la notifica di completamento e si
    # RISVEGLIA da sola per dare il verdetto. La finestra fa in tempo a chiudersi da sola
    # (auto-chiusura lato HTML); le do un margine prima di spegnere il mini-server.
    print("[persistente] chiudo tra poco; il verdetto lo dà la chat operativa.")
    time.sleep(12)
    print("[persistente] fine.")

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n[persistente] interrotto.")
