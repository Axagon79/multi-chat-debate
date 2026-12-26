# HOOK UserPromptSubmit — promemoria per l'annotazione dei marker nel taccuino.
#
# Problema risolto: il modello, preso dal lavoro, "dimentica" di annotare i momenti
# importanti. Questo hook scatta AD OGNI messaggio dell'utente (rigido, non dipende dalla
# buona volontà del modello) e INIETTA un breve promemoria che il modello legge PRIMA di
# rispondere: "valuta se è emerso un marker e, se sì, annotalo subito con taccuino.py".
#
# Lo script NON capisce il contenuto e NON annota da sé (un hook è deterministico): si
# limita a ricordare. La decisione su COSA annotare resta al modello, che ha l'intelligenza.
#
# Per-conversazione: ogni chat ha il suo taccuino-<id>.md (id = CLAUDE_CODE_SESSION_ID).
# Lo hook mostra anche cosa è già annotato, così il modello non duplica.
#
# Output: JSON con hookSpecificOutput.additionalContext (formato richiesto da Claude Code
# per UserPromptSubmit). Se qualcosa va storto, esce silenzioso (mai bloccare l'utente).

import os, sys, json

QUI = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(os.path.dirname(QUI), "bin")  # hooks/ e bin/ sono fratelli nel plugin

MARKER = "SCOPERTA, CONTRADDIZIONE, IDEA, SOLUZIONE, APERTO, DA-APPROFONDIRE, DECISIONE, TRAPPOLA, VINCOLO, DUBBIO"

def _slug(sid):
    sid = (sid or "").strip()
    return "".join(c for c in sid if c.isalnum() or c in "-_") or "locale"

def main():
    try:
        # Le due chat DIBATTENTI (lanciate dal motore con MCD_DEBATER=1) NON devono ricevere
        # il promemoria del taccuino: non hanno taccuino, non operano, per loro è solo rumore
        # (una di esse ha reagito spiegando "non posso eseguire l'annotazione"). Esco muto:
        # il promemoria vale SOLO per la chat-3 coordinatore.
        if os.environ.get("MCD_DEBATER"):
            return
        # l'id sessione arriva su stdin (UserPromptSubmit); fallback su env var
        sid = ""
        try:
            data = json.load(sys.stdin)
            sid = data.get("session_id", "")
        except Exception:
            pass
        if not sid:
            sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        slug = _slug(sid)
        taccuino = os.path.join(BIN, f"taccuino-{slug}.md")
        firma = os.path.join(BIN, f"debate-attiva-{slug}")  # creata da /debate in questa chat

        # --- RICARICA SENTINELLA (auto) -------------------------------------------------
        # Problema: la sentinella (attesa_coordinatore.py) MUORE appena sveglia la chat-3
        # (Ask coordinator) o scade. Da sola NON può rilanciarsi: solo Claude può lanciare
        # un task in background. Se nessuno la rilancia, il bottone "Ask coordinator" diventa
        # muto (campanello senza pila). Qui, a OGNI messaggio dell'utente, se il dibattito è
        # ancora vivo MA non risulta una sentinella in ascolto, iniettiamo un'istruzione
        # esplicita a Claude di rilanciarla. Così la "pila" si ricarica da sola, di fatto.
        #
        # Come capiamo lo stato (solo lettura di file, deterministico):
        #  - dibattito vivo  = c'è la firma debate-attiva-<id> di QUESTA chat, c'è dibattito.json
        #                      e manca ponte-stop-<id>
        #  - sentinella viva = esiste il lock sentinella-attiva-<id> (lo crea/rimuove la sentinella)
        ricarica = ""
        try:
            stop_file = os.path.join(BIN, f"ponte-stop-{slug}")
            dib_file = os.path.join(BIN, "dibattito.json")
            sentinella_lock = os.path.join(BIN, f"sentinella-attiva-{slug}")
            # dibattito.json è unico per tutte le chat: senza la firma l'avviso compariva
            # anche nelle chat dove /debate non è mai stato lanciato.
            dibattito_vivo = (os.path.exists(firma) and os.path.exists(dib_file)
                              and not os.path.exists(stop_file))
            sentinella_viva = os.path.exists(sentinella_lock)
            if dibattito_vivo and not sentinella_viva:
                ricarica = (
                    "\n\n[multi-chat-debate · SENTINELLA DA RILANCIARE] C'è un dibattito ancora "
                    "vivo ma NON risulta una sentinella in ascolto: il bottone 'Ask coordinator' "
                    "adesso NON ti sveglierebbe. Se non l'hai già fatto in questo turno, RILANCIA "
                    "la sentinella in background AGGANCIATO (run_in_background: true) con:\n"
                    f"  python -u \"{os.path.join(BIN, 'attesa_coordinatore.py')}\"\n"
                    "Falla partire PRIMA di rispondere all'utente, così la 'pila' del campanello "
                    "torna carica. Non disturbare l'utente spiegando: rilanciala e basta."
                )
        except Exception:
            ricarica = ""
        # --------------------------------------------------------------------------------

        # L'hook lavora SEMPRE in background: il promemoria di annotare esce in OGNI chat,
        # dal primo messaggio (così il taccuino si riempie da subito). La FIRMA decide solo
        # la VISIBILITA' dell'avviso all'utente, NON se annotare:
        #  - con firma (chat dove hai fatto /debate)  -> mostra '📌 annotato' in chat;
        #  - senza firma (chat normale)               -> annota in silenzio, niente '📌'.
        visibile = os.path.exists(firma)

        gia = ""
        try:
            with open(taccuino, encoding="utf-8") as f:
                righe = [r.strip() for r in f if r.strip()]
            if righe:
                gia = "\nGià annotato (non duplicare):\n" + "\n".join(righe[-12:])
        except Exception:
            pass
        vis = ("Dopo aver annotato, mostra all'utente una riga '📌 annotato [MARKER]: ...'."
               if visibile else
               "Dopo aver annotato, mostra all'utente SOLO l'icona '📌' (nient'altro: niente "
               "marker, niente testo, niente spiegazione) — è un segnale minimo che hai "
               "annotato, senza disturbare la chat normale.")
        promemoria = (
            "[multi-chat-debate · taccuino] Se nell'ultimo scambio è emerso qualcosa che ricade "
            f"in uno di questi marker — {MARKER} — ANNOTALO SUBITO (prima di rispondere) con:\n"
            f"  python \"{os.path.join(BIN, 'taccuino.py')}\" aggiungi <MARKER> \"riga sintetica\"\n"
            "REGOLA DI SCRITTURA (importante): la riga deve essere AUTO-CONTENUTA — comprensibile "
            "da chi NON ha seguito la conversazione. Il taccuino viene passato così com'è alle due "
            "chat del dibattito: niente riferimenti vaghi ('il bug di prima', 'quella cosa', 'come "
            "dicevamo'); scrivi il fatto per intero (cosa, dove, perché). Es. NO: 'risolto il "
            "problema'; SÌ: 'risolto: la finestra restava cieca in pausa perché il server moriva "
            "col motore — fix: backend ponte separato'. Una riga, ma completa e chiara da sola.\n"
            + vis + " Se non è emerso nulla di marcabile, ignora questo promemoria e rispondi "
            "normalmente." + gia + ricarica
        )
        out = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                      "additionalContext": promemoria}}
        print(json.dumps(out))
    except Exception:
        pass  # mai bloccare l'utente per un errore del promemoria

if __name__ == "__main__":
    main()
