# Traduzione degli eventi di `claude -p --output-format stream-json` in AZIONI brevi
# da mostrare in diretta nella finestrella ("sto leggendo X", "non trovato Y").
# Funzioni PURE: non leggono stream, non chiamano claude. Ricevono un evento già
# parsato (dict) e ritornano una riga corta o None.
#
# Regole d'oro (volute dall'utente):
#  - UNA riga corta per azione, col nome del file/oggetto. MAI il contenuto letto.
#  - Mostrare anche i tentativi FALLITI (es. file non trovato): dicono che la chat
#    ha provato e non c'è arrivata.
#  - Le due chat sono in sola lettura: gli unici tool attesi sono Read/Glob/Grep
#    (+ git log/diff/... via Bash). Niente codice in modifica da mostrare.

import os, json

def _nome_breve(path):
    """Dal path tieni solo il nome file (niente cartelle lunghe), per non fare papiri."""
    if not path:
        return ""
    return os.path.basename(path.rstrip("/\\")) or path

def azione_da_tool_use(nome_tool, inp):
    """Frase corta per un tool_use in PARTENZA (esito non ancora noto)."""
    inp = inp or {}
    if nome_tool == "Read":
        return f"📖 leggo {_nome_breve(inp.get('file_path'))}"
    if nome_tool == "Glob":
        return f"🔍 cerco file {inp.get('pattern','')}".strip()
    if nome_tool == "Grep":
        return f"🔍 cerco \"{inp.get('pattern','')}\""
    if nome_tool == "Bash":
        # mostro solo il comando, non l'output; accorcio
        cmd = (inp.get("command") or "").strip()
        cmd = cmd.split("\n")[0][:50]
        return f"⚙️ {cmd}"
    # altri tool (non attesi in sola lettura): nome nudo, senza dettagli
    return f"• {nome_tool}"

def esito_da_tool_result(is_error):
    """Suffisso d'esito per l'azione appena conclusa. None = nessun suffisso."""
    if is_error:
        return "✋ non trovato / errore"
    return None  # successo: l'azione di partenza basta, non aggiungo rumore

def estrai_azioni(eventi):
    """Da una lista di eventi stream-json (già parsati come dict) ricava la lista di
    azioni brevi, in ordine. Ogni azione è una stringa. Le letture riuscite restano
    com'erano ('📖 leggo X'); quelle fallite diventano '📖 leggo X — ✋ non trovato'.
    Ritorna anche il testo finale (campo result), se presente.
    NOTA: questa è la versione 'batch' per i test; il motore farà lo stesso in streaming."""
    azioni = []
    testo_finale = None
    pendenti = []  # tool_use in attesa del proprio risultato (per appaiare l'esito)
    for ev in eventi:
        t = ev.get("type")
        if t == "assistant":
            for blk in ev.get("message", {}).get("content", []):
                if blk.get("type") == "tool_use":
                    frase = azione_da_tool_use(blk.get("name"), blk.get("input"))
                    pendenti.append([blk.get("id"), frase])
                    azioni.append(frase)
        elif t == "user":
            for blk in ev.get("message", {}).get("content", []):
                if blk.get("type") == "tool_result":
                    if blk.get("is_error"):
                        # marco l'ultima azione corrispondente come fallita
                        tid = blk.get("tool_use_id")
                        for p in pendenti:
                            if p[0] == tid:
                                idx = azioni.index(p[1]) if p[1] in azioni else -1
                                if idx >= 0:
                                    azioni[idx] = p[1] + " — ✋ non trovato"
                                break
        elif t == "result":
            testo_finale = (ev.get("result") or "").strip()
    return azioni, testo_finale


# --- Versione STREAMING (usata dal motore, riga per riga) -------------------
# Il motore legge lo stdout di `claude -p --output-format stream-json` UNA RIGA
# alla volta, mentre arriva, e per ogni riga chiama processa_riga(). Questa
# aggiorna uno "stato_parser" (dict mutabile) e restituisce un dict con cosa è
# cambiato, così il motore può scrivere subito l'azione nella finestrella.
# stato_parser = {"pendenti": {tool_id: indice_in_azioni}, "azioni": [...], "result": None}

def nuovo_stato_parser():
    return {"pendenti": {}, "azioni": [], "result": None, "session_id": None,
            "costo_usd": 0.0, "token": 0}

def processa_riga(riga, sp):
    """Processa una riga di stream-json. Aggiorna sp in-place.
    Ritorna:
      ("azione", frase)         quando parte un nuovo tool_use (frase da mostrare);
      ("esito", indice, fallita) quando arriva il risultato di un tool (per marcarlo);
      ("result", testo)         quando arriva la risposta finale;
      None                       per righe non rilevanti (system, ecc.).
    Non solleva: una riga malformata viene ignorata."""
    riga = (riga or "").strip()
    if not riga:
        return None
    try:
        ev = json.loads(riga)
    except Exception:
        return None
    t = ev.get("type")
    if t == "assistant":
        for blk in ev.get("message", {}).get("content", []):
            if blk.get("type") == "tool_use":
                frase = azione_da_tool_use(blk.get("name"), blk.get("input"))
                sp["azioni"].append(frase)
                sp["pendenti"][blk.get("id")] = len(sp["azioni"]) - 1
                return ("azione", frase)
    elif t == "user":
        for blk in ev.get("message", {}).get("content", []):
            if blk.get("type") == "tool_result" and blk.get("is_error"):
                idx = sp["pendenti"].get(blk.get("tool_use_id"))
                if idx is not None and 0 <= idx < len(sp["azioni"]):
                    sp["azioni"][idx] = sp["azioni"][idx] + " — ✋ non trovato"
                    return ("esito", idx, True)
    elif t == "result":
        sp["result"] = (ev.get("result") or "").strip()
        sp["session_id"] = ev.get("session_id")
        # costo e token del turno (gia' calcolati da Claude Code, corretti per modello)
        try:
            sp["costo_usd"] = float(ev.get("total_cost_usd") or 0.0)
        except Exception:
            sp["costo_usd"] = 0.0
        u = ev.get("usage") or {}
        try:
            sp["token"] = int(u.get("input_tokens", 0) or 0) + int(u.get("output_tokens", 0) or 0)
        except Exception:
            sp["token"] = 0
        return ("result", sp["result"])
    return None
