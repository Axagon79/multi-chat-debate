# SENTINELLA — il task che SVEGLIA la chat-3 quando l'utente preme "Ask coordinator".
#
# Idea: la chat-3 (coordinatore) si risveglia da sola SOLO quando un task in background
# AGGANCIATO che ha lanciato lei TERMINA (è il meccanismo della notifica di completamento,
# lo stesso dei round). Una pagina web o il ponte NON possono svegliarla da fuori.
#
# Questa sentinella è quel task: la chat-3 la lancia (background agganciato) e poi continua
# a chattare con l'utente. La sentinella resta ferma — un'attesa leggera, un controllo al
# secondo — finché non compare il file 'sveglia-coordinatore-<id>' (scritto dal ponte quando
# l'utente preme Ask coordinator). Appena lo vede: cancella il file e TERMINA. La sua morte
# fa arrivare la notifica alla chat-3, che si sveglia, legge dibattito.json e riassume.
#
# Limite di sicurezza: non aspetta all'infinito. Dopo TIMEOUT secondi termina comunque
# (la chat-3 si sveglia e, non trovando la sveglia, capisce che è scaduta e rilancia la
# sentinella se il dibattito è ancora vivo). Così non resta un task appeso per sempre.

import os, sys, time

QUI = os.path.dirname(os.path.abspath(__file__))

def _slug():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    return "".join(c for c in sid if c.isalnum() or c in "-_") or "locale"

SVEGLIA_FILE = os.path.join(QUI, f"sveglia-coordinatore-{_slug()}")
STOP_FILE = os.path.join(QUI, f"ponte-stop-{_slug()}")   # se il dibattito chiude, esco anch'io
# LOCK "sentinella viva": esiste finché questa sentinella è in ascolto. Lo crea all'avvio e lo
# rimuove quando termina (qualunque sia il motivo). L'hook UserPromptSubmit lo legge per capire
# se serve rilanciare la sentinella (campanello "Ask coordinator" senza pila) — vedi
# promemoria_taccuino.py, sezione RICARICA SENTINELLA.
LOCK_FILE = os.path.join(QUI, f"sentinella-attiva-{_slug()}")

TIMEOUT = 1800   # 30 min: oltre, termino comunque (la chat-3 rilancia se serve)

def main():
    # segno che la sentinella è viva: l'hook lo userà per NON chiedere un rilancio inutile
    try:
        with open(LOCK_FILE, "w", encoding="utf-8") as f:
            f.write("1")
    except Exception:
        pass
    try:
        inizio = 0
        while inizio < TIMEOUT:
            # l'utente ha premuto Ask coordinator?
            if os.path.exists(SVEGLIA_FILE):
                try:
                    os.remove(SVEGLIA_FILE)   # consumo la sveglia
                except Exception:
                    pass
                print("ask-coordinator")     # motivo del risveglio (la chat-3 lo legge)
                return
            # il dibattito è stato chiuso (End debate)? allora non serve più la sentinella
            if os.path.exists(STOP_FILE):
                print("dibattito-chiuso")
                return
            time.sleep(1)
            inizio += 1
        print("timeout")   # scaduta: la chat-3 capirà che non c'è stata richiesta
    finally:
        # la sentinella sta morendo (Ask coordinator / chiuso / timeout): tolgo il lock così
        # l'hook, al prossimo messaggio dell'utente, sa che va rilanciata (se il dibattito vive)
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass

if __name__ == "__main__":
    main()
