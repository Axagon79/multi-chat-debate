# TACCUINO DEL CONTESTO — la "chat compressa" del multi-chat-debate.
#
# Mentre l'utente parla con la chat-3 (il coordinatore), la chat-3 riconosce i momenti
# che ricadono in uno dei 10 MARKER definiti sotto e li annota qui: UNA riga sintetica
# per voce. Il TIMESTAMP reale lo mette QUESTO script (la chat non sa l'ora: la legge il
# codice), cosi' oltre alla cronologia si vede quanto tempo passa tra un marker e l'altro.
#
# Al momento di un dibattito, la chat-3 ASSEMBLA tutte le voci in un racconto cronologico
# compatto (non le passa grezze): le due chat ricevono cosi' il contesto di tutta la
# conversazione — scoperte iniziali comprese — in pochi token.
#
# L'utente comanda il taccuino tramite la chat-3:
#   elenca  -> mostra le voci numerate
#   aggiungi <MARKER> "riga"        -> annota (anche forzato dall'utente)
#   rimuovi <numero>                -> toglie una voce
#   modifica <numero> <MARKER> "riga" -> riscrive una voce
# Il file e' per-conversazione: taccuino-<CLAUDE_CODE_SESSION_ID>.md
#
# I 10 marker (catalogo fisso): la chat NON inventa etichette, applica QUESTE.

import os, sys
from datetime import datetime

MARKER = {
    "SCOPERTA":       "un fatto nuovo che prima non si sapeva (es. un file rinominato, un comportamento inatteso del codice)",
    "CONTRADDIZIONE": "due cose che si contraddicono (codice vs doc, due parti che non tornano)",
    "IDEA":           "una proposta o spunto nuovo da non perdere",
    "SOLUZIONE":      "un problema difficile risolto, con la soluzione trovata",
    "APERTO":         "qualcosa rimasto irrisolto, una domanda senza risposta",
    "DA-APPROFONDIRE":"toccato di sfuggita ma non scavato davvero",
    "DECISIONE":      "una scelta presa, da fissare per non ridiscuterla",
    "TRAPPOLA":       "un errore fatto o un inganno da evitare (un nome che confonde, una via gia' provata che non funziona)",
    "VINCOLO":        "un paletto o requisito da rispettare sempre (es. la UX deve restare semplice, non toccare il file X)",
    "DUBBIO":         "un sospetto non confermato, qualcosa di cui non siamo sicuri e va verificato",
}

QUI = os.path.dirname(os.path.abspath(__file__))

def _slug():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    return "".join(c for c in sid if c.isalnum() or c in "-_") or "locale"

def percorso_taccuino():
    return os.path.join(QUI, f"taccuino-{_slug()}.md")

def _righe():
    try:
        with open(percorso_taccuino(), encoding="utf-8") as f:
            return [r.rstrip("\n") for r in f if r.strip()]
    except Exception:
        return []

def _scrivi(righe):
    with open(percorso_taccuino(), "w", encoding="utf-8") as f:
        f.write("\n".join(righe) + ("\n" if righe else ""))

def _voce(marker, testo):
    ora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # ORA REALE dal codice
    return f"- [{ora}] [{marker}] {' '.join((testo or '').split())}"

def percorso_firma():
    return os.path.join(QUI, f"debate-attiva-{_slug()}")

def attiva():
    """Crea la FIRMA debate-attiva-<id>: dice all'hook che in QUESTA chat la skill è attiva,
    quindi l'avviso '📌 annotato' diventa visibile all'utente. /debate la chiama all'avvio.
    Crea anche il taccuino vuoto se manca. Idempotente."""
    p = percorso_taccuino()
    if not os.path.exists(p):
        open(p, "w", encoding="utf-8").close()
    open(percorso_firma(), "w", encoding="utf-8").close()
    return True, percorso_firma()

def elenca():
    righe = _righe()
    if not righe:
        return True, "(taccuino vuoto)"
    return True, "\n".join(f"{i+1}. {r}" for i, r in enumerate(righe))

def aggiungi(marker, testo):
    marker = (marker or "").strip().upper()
    if marker not in MARKER:
        return False, f"marker sconosciuto '{marker}'. Validi: {', '.join(MARKER)}"
    if not (testo or "").strip():
        return False, "testo vuoto"
    righe = _righe(); riga = _voce(marker, testo); righe.append(riga); _scrivi(righe)
    return True, riga

def rimuovi(numero):
    righe = _righe()
    try:
        n = int(numero)
    except Exception:
        return False, "numero non valido"
    if n < 1 or n > len(righe):
        return False, f"numero fuori range (1-{len(righe)})"
    tolta = righe.pop(n - 1); _scrivi(righe)
    return True, tolta

def modifica(numero, marker, testo):
    righe = _righe()
    try:
        n = int(numero)
    except Exception:
        return False, "numero non valido"
    if n < 1 or n > len(righe):
        return False, f"numero fuori range (1-{len(righe)})"
    marker = (marker or "").strip().upper()
    if marker not in MARKER:
        return False, f"marker sconosciuto '{marker}'. Validi: {', '.join(MARKER)}"
    if not (testo or "").strip():
        return False, "testo vuoto"
    righe[n - 1] = _voce(marker, testo); _scrivi(righe)
    return True, righe[n - 1]

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print("uso: elenca | aggiungi <MARKER> \"riga\" | rimuovi <n> | modifica <n> <MARKER> \"riga\"")
        print("marker:", ", ".join(MARKER)); sys.exit(2)
    cmd = a[0].lower()
    if cmd == "attiva":
        ok, msg = attiva(); print("skill attiva (firma): " + msg); sys.exit(0)
    elif cmd == "elenca":
        ok, msg = elenca(); print(msg); sys.exit(0)
    elif cmd == "aggiungi" and len(a) >= 3:
        ok, msg = aggiungi(a[1], " ".join(a[2:]))
        print(("📌 annotato " if ok else "errore: ") + msg); sys.exit(0 if ok else 1)
    elif cmd == "rimuovi" and len(a) >= 2:
        ok, msg = rimuovi(a[1])
        print(("🗑️ rimossa " if ok else "errore: ") + msg); sys.exit(0 if ok else 1)
    elif cmd == "modifica" and len(a) >= 4:
        ok, msg = modifica(a[1], a[2], " ".join(a[3:]))
        print(("✏️ modificata " if ok else "errore: ") + msg); sys.exit(0 if ok else 1)
    else:
        print("comando o argomenti non validi"); sys.exit(2)
