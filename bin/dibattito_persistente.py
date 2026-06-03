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
INTERVENTO_FILE = os.path.join(QUI, "intervento.txt")  # voce del COORDINATORE da iniettare nel prossimo round (riga 1 opzionale: "da: c1"/"da: c2")

def _taccuino_path():
    """Il taccuino di QUESTA conversazione (stesso id usato per sessioni/round)."""
    return os.path.join(QUI, f"taccuino-{_slug_sess()}.md")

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

# TERZO INTERLOCUTORE: oltre alle due chat pari, può entrare nel confronto il COORDINATORE
# (l'umano e la sua chat-3 parlano con UNA voce sola: per te, dibattente, è sempre "il
# COORDINATORE", non distingui chi l'ha scritta). Non è un arbitro passivo: è un partecipante
# che a volte interviene con obiezioni, richieste di verificare un file/una regola, o spunti.
# Quando interviene, NON è contesto da assorbire in silenzio: è una voce a cui DEVI rispondere
# nel merito, per prima, come faresti con l'altra chat.
BLOCCO_COORDINATORE = (
    "TERZO INTERLOCUTORE. Questo non è solo un confronto a due: può intervenire un terzo "
    "partecipante, il COORDINATORE (chi sovrintende il dibattito). Quando il COORDINATORE "
    "prende la parola, trattalo come una voce viva del confronto: rispondi PRIMA a lui, nel "
    "merito — accogli o controbatti con onestà, verifica ciò che chiede — e solo dopo prosegui "
    "con l'altra chat. Non ignorarlo e non limitarti a prenderne atto: è un confronto a tre. ")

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
            + BLOCCO_COORDINATORE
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

# STATO DEL DIBATTITO A ROUND (separato da SESSIONI_FILE: questo è effimero, vive solo per
# il dibattito corrente). Tiene il quale-round-siamo e i turni già fatti, così quando il
# motore MUORE a fine round (per svegliare la chat-3) e poi RINASCE al round successivo,
# riprende esattamente da dove era — senza azzerare lo storico. Un round = 2 turni (c1+c2).
ROUND_FILE = os.path.join(QUI, f"round-{_slug_sessione()}.json")

def carica_round():
    """Stato del dibattito a round per QUESTA conversazione. Ritorna un dict con:
      - attivo: c'è un dibattito a round in corso? (False = nessuno, o concluso)
      - round_fatti: quanti round (2 turni) già completati
      - turni: lista turni accumulati (per non perdere lo storico tra una morte e l'altra)
      - argomento, ordine, lente_di, attaccante: parametri fissati all'avvio del dibattito
      - prossimo_messaggio: cosa dire alla chat che apre il prossimo round (intervento incluso)
    File assente/illeggibile -> dibattito non attivo (si parte da zero)."""
    try:
        with open(ROUND_FILE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {"attivo": False}

def salva_round(d):
    """Scrive lo stato a round in modo ATOMICO (temp + os.replace)."""
    tmp = ROUND_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, ROUND_FILE)
    except Exception as e:
        print(f"[persistente] attenzione: non ho salvato lo stato a round ({e})")

def azzera_round():
    """Cancella lo stato a round (dibattito finito o resettato). Idempotente."""
    try:
        if os.path.exists(ROUND_FILE):
            os.remove(ROUND_FILE)
    except Exception:
        pass

def leggi_e_consuma_intervento():
    """Legge la voce del COORDINATORE da INTERVENTO_FILE (se presente) e lo CONSUMA
    (cancella il file), così vale per UN solo round. Formato: una prima riga opzionale
    'da: c1' / 'da: c2' indica chi deve APRIRE il round dopo l'intervento (chi riparte);
    il resto è il testo dell'intervento. Ritorna (testo_o_None, riparti_da_o_None)."""
    try:
        if not os.path.exists(INTERVENTO_FILE):
            return None, None
        with open(INTERVENTO_FILE, encoding="utf-8") as f:
            righe = f.read().splitlines()
        os.remove(INTERVENTO_FILE)  # consumato: vale per un round solo
        riparti = None
        if righe and righe[0].strip().lower().startswith("da:"):
            v = righe[0].split(":", 1)[1].strip().lower()
            riparti = "c1" if v == "c1" else ("c2" if v == "c2" else None)
            righe = righe[1:]
        testo = "\n".join(righe).strip()
        return (testo or None), riparti
    except Exception:
        return None, None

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
    # SO_REUSEADDR va impostato PRIMA del bind: TCPServer fa il bind dentro __init__
    # (bind_and_activate=True di default), quindi un allow_reuse_address messo DOPO non ha
    # effetto. Lo fissiamo come attributo di classe così la porta 8777 resta riprendibile
    # anche in TIME_WAIT su Windows -> a ogni rinascita del motore la finestra si riaggancia
    # alla STESSA porta e non resta cieca.
    socketserver.TCPServer.allow_reuse_address = True
    for porta in range(PORTA_BASE, PORTA_BASE + 20):
        try:
            httpd = socketserver.TCPServer(("127.0.0.1", porta), handler)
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
    # MCD_DEBATER=1: marca le due chat dibattenti, così l'hook del taccuino TACE per loro
    # (il promemoria di annotare i marker vale solo per la chat-3 coordinatore; le dibattenti
    # non hanno taccuino e non operano: per loro quel promemoria è rumore, e una di esse ha
    # già reagito spiegando "non posso eseguire l'annotazione"). Erediita il resto dell'ambiente.
    env = dict(os.environ); env["MCD_DEBATER"] = "1"
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, shell=True, text=True, encoding="utf-8", bufsize=1, cwd=cwd, env=env)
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

def prepara_dibattito():
    """PRIMO LANCIO di un dibattito: fissa i parametri (ordine, lenti, sistema) e li salva
    in ROUND_FILE, così i round successivi (motore che rinasce) li ritrovano identici.
    Azzera lo stato visibile (turni, contatori parziali). Ritorna il dict-round iniziale."""
    global attaccante_corrente
    stato.update({"turni": [], "typing": None, "stato": "aperta", "verdetto": None,
                  "esito_chiusura": None, "nota_timeout": None, "azioni_correnti": [],
                  "costo_dibattito": 0.0, "token_dibattito": 0,
                  "costo_totale": COSTO_TOTALE, "token_totale": TOKEN_TOTALE}); salva()

    # --- Triangolo lente -> ordine -> etichetta (alternanza B) ---------------
    # (identico a prima: deciso UNA volta all'avvio, poi congelato nel ROUND_FILE)
    con_lenti = bool(LENTE_1 and LENTE_2)
    if con_lenti:
        attaccante = attaccante_corrente
        difensore = "c2" if attaccante == "c1" else "c1"
        lente_di = {attaccante: LENTE_1, difensore: LENTE_2}
        ordine = [attaccante, difensore]            # LENTE-1 (scomoda) apre
    else:
        lente_di = {"c1": None, "c2": None}
        ordine = ["c1", "c2"]

    if NOTA_LENTI:
        print(f"[persistente] NOTA lenti: {NOTA_LENTI}")
        stato["nota_lenti"] = NOTA_LENTI; salva()

    # CONTESTO sempre garantito (anti-dimenticanza). Se la chat-3 NON ha scritto contesto.txt,
    # il motore lo crea DA SOLO copiando il taccuino della conversazione (taccuino-<id>.md):
    # ogni riga del taccuino è già auto-contenuta, quindi una copia-incolla basta. Così le due
    # chat ricevono SEMPRE il contesto, anche se la chat-3 si dimentica di assemblarlo.
    if not (CONTESTO_FILE and os.path.exists(CONTESTO_FILE)):
        tacc = _taccuino_path()
        if os.path.exists(tacc):
            try:
                with open(tacc, encoding="utf-8") as f:
                    contenuto = f.read().strip()
                if contenuto:
                    intestazione = ("QUADRO DELLA CONVERSAZIONE (annotazioni cronologiche del "
                                    "coordinatore: scoperte, decisioni, vincoli, punti aperti).\n\n")
                    with open(CONTESTO_FILE, "w", encoding="utf-8") as f:
                        f.write(intestazione + contenuto)
                    print("[persistente] contesto.txt mancante: generato dal taccuino (fallback automatico).")
            except Exception as e:
                print(f"[persistente] non ho potuto generare contesto dal taccuino ({e})")

    # Messaggio di apertura del primo turno: istruzione di leggere il contesto + argomento.
    if CONTESTO_FILE and os.path.exists(CONTESTO_FILE):
        istruzione_ctx = (f"PRIMA di tutto, leggi con lo strumento Read il file:\n{CONTESTO_FILE}\n"
                          f"È il quadro aggiornato della conversazione finora (scoperte, decisioni, "
                          f"vincoli, punti aperti): tienine conto in tutto il dibattito.\n\n")
    else:
        istruzione_ctx = ""
    prossimo = (f"{istruzione_ctx}ARGOMENTO DEL DIBATTITO:\n{ARGOMENTO}\n\n"
                f"Apri tu il dibattito col tuo primo intervento.")

    rd = {"attivo": True, "round_fatti": 0, "turni": [],
          "argomento": ARGOMENTO, "ordine": ordine, "lente_di": lente_di,
          "con_lenti": con_lenti, "prossimo_messaggio": prossimo,
          "costo_dibattito": 0.0, "token_dibattito": 0}
    salva_round(rd)
    return rd


def esegui_round():
    """Fa UN round (2 turni: prima ordine[0], poi ordine[1]) e poi RITORNA — il motore
    muore subito dopo, così la chat-3 (che ha lanciato il task agganciato) si risveglia,
    riassume e — al via dell'utente — rilancia il motore per il round successivo.
    Primo lancio -> prepara_dibattito(); lanci successivi -> riprende da ROUND_FILE
    (le due chat RICORDANO via --resume, qui serve solo riallineare lo storico visibile).
    Aggiorna ROUND_FILE a fine round; se il confronto si chiude (chiusura valida) o va in
    timeout, chiude il dibattito, archivia e azzera lo stato a round."""
    global attaccante_corrente, COSTO_TOTALE, TOKEN_TOTALE

    rd = carica_round()
    nuovo = not rd.get("attivo")
    if nuovo:
        rd = prepara_dibattito()

    # SE GIRO SOTTO IL PONTE (MCD_PONTE=1): NON apro server né finestra — ci pensa il ponte,
    # che è sempre acceso e serve la finestra anche in pausa. Senza ponte (lancio diretto/test
    # legacy), mantengo il vecchio comportamento: apro il server e, al primo round, la finestra.
    sotto_ponte = bool(os.environ.get("MCD_PONTE"))
    n_round = rd["round_fatti"] + 1
    if not sotto_ponte:
        avvia_server(); time.sleep(0.3)
        # La finestra si apre UNA volta sola, al primo round. Nei round successivi il motore
        # rinasce e rifà il server, ma la finestra è già aperta (resta viva tra una morte e
        # l'altra): NON la riapro, altrimenti si accumulerebbero più finestre.
        if rd["round_fatti"] == 0:
            apri_popup(f"http://localhost:{PORTA}/dibattito.html")
            print(f"[persistente] finestrella aperta. Round {n_round} (chat persistenti)...\n")
        else:
            print(f"[persistente] Round {n_round} (ripresa, finestra già aperta)...\n")
    else:
        print(f"[persistente] Round {n_round} (sotto ponte: finestra gestita dal ponte)...\n")

    ordine = rd["ordine"]
    lente_di = rd["lente_di"]
    con_lenti = rd["con_lenti"]
    nome = {"c1": "CHAT-1", "c2": "CHAT-2"}
    sistema_di = {l: prompt_sistema(nome[l], lente_di.get(l)) for l in ("c1", "c2")}

    # ripristino lo storico visibile (turni dei round precedenti) così la finestra mostra
    # tutto il dibattito, non solo l'ultimo round.
    stato["turni"] = list(rd.get("turni", []))
    stato["stato"] = "aperta"; stato["typing"] = None
    stato["costo_dibattito"] = float(rd.get("costo_dibattito", 0.0))
    stato["token_dibattito"] = int(rd.get("token_dibattito", 0))
    stato["costo_totale"] = COSTO_TOTALE; stato["token_totale"] = TOKEN_TOTALE
    salva()

    ultimo = rd["prossimo_messaggio"]
    stato.pop("proposta_chiusura", None)   # azzero: la proposta vale per il round corrente

    # INTERVENTO DEL COORDINATORE (terzo interlocutore). Se l'utente/chat-3 ha lasciato una
    # voce in intervento.txt, la inietto in QUESTO round: la chat che apre deve rispondere
    # PRIMA al COORDINATORE (soluzione emersa: non è una nota di contesto, è una voce viva a
    # cui si replica). Opzionale "da: c1/c2" per scegliere chi apre. Lo mostro anche nella
    # finestra come turno 'coord' (bolla centrale), così l'utente lo vede nel flusso.
    intervento, riparti_da = leggi_e_consuma_intervento()
    if intervento:
        if riparti_da in ("c1", "c2"):
            ordine = [riparti_da, "c2" if riparti_da == "c1" else "c1"]
        stato["turni"].append({"lato": "coord", "testo": intervento, "timbro": "", "azioni": []})
        salva()
        ultimo = (f"È intervenuto il COORDINATORE nel confronto:\n\n«{intervento}»\n\n"
                  f"Rispondi PRIMA a lui, nel merito (accogli o controbatti con onestà, verifica "
                  f"ciò che chiede), e SOLO DOPO prosegui col confronto. Chiudi col timbro come sempre.")

    # UN ROUND = 2 turni. ordine[0] apre, ordine[1] chiude.
    for j in range(2):
        lato = ordine[j]
        sistema = sistema_di[lato]
        stato["typing"] = lato
        stato["azioni_correnti"] = []
        salva()
        print(f"--- round {n_round}, turno {j+1}: {lato} ({datetime.now():%H:%M:%S})")

        sp_ref = {"sp": None}
        def on_azione(_frase, _lato=lato):
            stato["azioni_correnti"] = list(sp_ref["sp"]["azioni"]) if sp_ref["sp"] else []
            salva()
        risposta, sid = chiama(lato, sistema, ultimo, on_azione=on_azione, _sp_out=sp_ref)

        # CONTATORI token/costo (parziale + generale)
        c = float(sp_ref["sp"].get("costo_usd", 0.0)) if sp_ref["sp"] else 0.0
        tk = int(sp_ref["sp"].get("token", 0)) if sp_ref["sp"] else 0
        stato["costo_dibattito"] += c; stato["token_dibattito"] += tk
        COSTO_TOTALE += c; TOKEN_TOTALE += tk
        stato["costo_totale"] = COSTO_TOTALE; stato["token_totale"] = TOKEN_TOTALE
        salva_persistente()

        # TIMEOUT: la chat non ha parlato -> dibattito interrotto, chiudo lo stato a round.
        if risposta is None:
            nota = (f"timeout: {lato} non ha risposto entro il limite. Probabilmente stava "
                    f"investigando troppo a lungo. Il dibattito si è interrotto qui, non si è "
                    f"concluso: valutalo come incompleto.")
            print(f"[persistente] ANOMALIA {nota}")
            stato["typing"] = None; stato["stato"] = "interrotto"; stato["nota_timeout"] = nota
            salva()
            archivio = archivia_dibattito()
            if archivio: stato["archivio"] = archivio
            salva()
            azzera_round()   # dibattito finito (male): niente ripresa
            _spegni_con_margine()
            return

        tb = timbro(risposta)
        azioni_turno = list(sp_ref["sp"]["azioni"]) if sp_ref["sp"] else []
        stato["turni"].append({"lato": lato, "testo": pulisci(risposta), "timbro": tb,
                               "azioni": azioni_turno})
        stato["typing"] = None
        stato["azioni_correnti"] = []

        # LE CHAT NON CHIUDONO MAI DA SOLE: la chiusura la decide l'UTENTE (bottone End debate).
        # Se una chat firma [DISCUSSIONE CHIUSA] valida (attrito + timbro con oggetto), NON
        # chiudo il dibattito: lo registro come PROPOSTA di chiusura (esposta alla chat-3 e
        # alla finestra) e vado comunque in PAUSA. L'utente poi sceglie: Continue (riapre,
        # "non mi convince"), Ask coordinator, o End debate (chiude davvero).
        if "CHIUSA" in tb:
            ok_chiudi, motivo = chiusura_accettabile(stato["turni"], risposta)
            if ok_chiudi:
                # proposta di chiusura legittima: la segnalo ma NON chiudo
                stato["proposta_chiusura"] = estrai_timbro(risposta)
                print(f"   [proposta di chiusura dalle chat] {motivo} — decide l'utente")
            # in entrambi i casi il timbro nel turno resta com'è (informativo); niente rifiuto
            # forzato: se l'utente preme Continue, il prompt gli dirà di riaprire (vedi sotto).
        salva()
        print(f"{lato}: {pulisci(risposta)[:110]}...\n")

        # messaggio per il prossimo turno (semplice: l'altro replica). Il round prosegue
        # comunque fino ai suoi 2 turni; non c'è più break su chiusura (le chat non chiudono).
        ultimo = f"L'altro ha appena detto:\n\n{risposta}\n\nRibatti (col timbro finale)."

    # --- FINE ROUND -----------------------------------------------------------
    # Il motore NON chiude mai il dibattito: va SEMPRE in pausa. La chiusura la decide
    # l'utente (End debate, gestito dal ponte). Se le chat hanno proposto la chiusura,
    # preparo il messaggio del prossimo round: se l'utente preme Continue lo stesso, vuol
    # dire che NON è soddisfatto dell'accordo -> le chat devono riaprire e scavare ancora.
    proposta = stato.get("proposta_chiusura")
    if proposta:
        prossimo_msg = (
            "Avevate proposto di CHIUDERE, ma l'utente preme per continuare: vuol dire che "
            "NON è convinto della conclusione raggiunta. Non ripetete 'siamo d'accordo': "
            "rimettete in discussione l'accordo, cercate il punto debole che vi è sfuggito, "
            "un'alternativa migliore o un caso che non avete considerato. Riaprite davvero.\n\n"
            f"(Per riferimento, l'ultima posizione era:\n{ultimo})")
    else:
        prossimo_msg = ultimo

    rd.update({"round_fatti": n_round, "turni": stato["turni"],
               "prossimo_messaggio": prossimo_msg,
               "costo_dibattito": stato["costo_dibattito"],
               "token_dibattito": stato["token_dibattito"]})
    salva_round(rd)
    stato["typing"] = None; stato["stato"] = "pausa"   # la chat-3/HTML legge 'pausa'
    stato["round_fatti"] = n_round                     # esposto alla finestra
    salva()
    nota_p = " (le chat propongono la chiusura — decide l'utente)" if proposta else ""
    print(f"\n[persistente] round {n_round} finito — PAUSA{nota_p}.")

    _spegni_con_margine()


def _spegni_con_margine():
    """Il motore TERMINA dopo un breve margine, così la chat-3 (task agganciato) riceve la
    notifica di completamento e si RISVEGLIA. La finestra HTML resta aperta da sé tra un
    round e l'altro (non si auto-chiude in pausa); si chiude solo a dibattito concluso."""
    print("[persistente] chiudo tra poco; alla chat-3 il riassunto/verdetto.")
    time.sleep(8)
    print("[persistente] fine.")


def main():
    esegui_round()

if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n[persistente] interrotto.")
