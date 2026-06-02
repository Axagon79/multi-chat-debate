# Logica del "dissenso forzato" — funzioni PURE, isolate e testabili senza claude -p.
# Usate dal motore per decidere se una chiusura [DISCUSSIONE CHIUSA] è accettabile.
#
# Regole (fissate con l'utente):
#  - Chiusura accettabile SOLO se: CHAT-1 ha >=2 interventi E CHAT-2 ha >=2 interventi
#    (pavimento di attrito: 2 per lato, non 4 messaggi grezzi — una chat che parla
#    due volte di fila NON conta doppio), E è presente uno dei due timbri d'uscita
#    con un oggetto non vuoto:
#       [DISACCORDO REGISTRATO: <oggetto>]   -> hanno divergito e ora convergono
#       [CONVERGENZA GENUINA: <oggetto>]     -> erano d'accordo da subito, col perché
#  - Senza uno dei due timbri (o con oggetto vuoto) la chiusura va RIFIUTATA: la chat
#    va rimandata a continuare. Questo impedisce sia il collasso pigro sia il dissenso
#    fabbricato (entrambi i timbri portano con sé l'oggetto, esposto poi nel verdetto).
#
# Limite dichiarato del parsing: il timbro deve stare TUTTO su una riga. L'oggetto può
# contenere parentesi tonde e quadre interne; l'unico vincolo è "una riga sola".

import re

# Il timbro può stare ovunque nella riga (le chat spesso lo mettono in fondo a una frase,
# non su riga propria): cerco l'apertura '[DISACCORDO REGISTRATO:' in qualsiasi punto, poi
# prendo tutto fino a FINE RIGA come oggetto grezzo. NON uso un gruppo avido su ']' (si
# romperebbe con ']' interne): prendo fino a fine riga e spoglio una sola ']' dopo.
# Unico vincolo dichiarato: il timbro sta tutto su una riga.
_RE_DISACCORDO = re.compile(r'\[\s*DISACCORDO\s+REGISTRATO\s*:(.*)$',
                            re.IGNORECASE | re.MULTILINE)
_RE_CONVERGENZA = re.compile(r'\[\s*CONVERGENZA\s+GENUINA\s*:(.*)$',
                             re.IGNORECASE | re.MULTILINE)

def _ripulisci_oggetto(raw):
    """Dal testo grezzo dopo i ':' ricava l'oggetto. Tre passaggi, in ordine:
      1) se sulla stessa riga segue un altro timbro noto ([DISCUSSIONE ...] o un altro
         timbro d'uscita), taglio da lì in poi: l'oggetto NON deve inglobare la coda;
      2) spoglio una sola ']' finale (la chiusura del timbro);
      3) tolgo spazi.
    Le ']' interne all'oggetto, PRIMA della coda, restano."""
    o = raw
    # taglio una coda tipo "...] [DISCUSSIONE CHIUSA]" o "...] [CONVERGENZA GENUINA:..."
    coda = re.search(r'\]\s*\[\s*(?:DISCUSSIONE|DISACCORDO|CONVERGENZA)\b', o, re.IGNORECASE)
    if coda:
        o = o[:coda.start() + 1]  # tengo la ']' che chiude QUESTO timbro
    o = o.strip()
    if o.endswith("]"):
        o = o[:-1].strip()
    return o

def estrai_timbro(testo):
    """Cerca un timbro d'uscita nel testo di un messaggio. Ritorna un dict:
        {"tipo": "disaccordo"|"convergenza", "oggetto": "<str>"}  se ne trova UNO solo;
        {"tipo": "ambiguo", "oggetto": "<entrambi>", "disaccordo": .., "convergenza": ..}
            se compaiono ENTRAMBI: sono semanticamente opposti, quindi NON scegliamo in
            silenzio — segnaliamo l'anomalia, che la chat-3 esporrà nel verdetto;
        None  se nessun timbro valido (assente o con oggetto vuoto).
    """
    trovati = {}
    for tipo, rx in (("disaccordo", _RE_DISACCORDO), ("convergenza", _RE_CONVERGENZA)):
        for m in rx.finditer(testo):
            ogg = _ripulisci_oggetto(m.group(1))
            if ogg and tipo not in trovati:  # oggetto non vuoto; tengo il primo per tipo
                trovati[tipo] = ogg
    if not trovati:
        return None
    if len(trovati) == 2:
        return {"tipo": "ambiguo",
                "oggetto": f"disaccordo='{trovati['disaccordo']}' + convergenza='{trovati['convergenza']}'",
                "disaccordo": trovati["disaccordo"], "convergenza": trovati["convergenza"]}
    tipo, ogg = next(iter(trovati.items()))
    return {"tipo": tipo, "oggetto": ogg}

def conta_interventi(turni):
    """Conta gli interventi PER LATO, non i messaggi grezzi. `turni` è la lista di dict
    già accumulati dal motore: ognuno ha almeno la chiave 'lato' ('c1'/'c2').
    Ritorna (n_c1, n_c2)."""
    n1 = sum(1 for t in turni if t.get("lato") == "c1")
    n2 = sum(1 for t in turni if t.get("lato") == "c2")
    return n1, n2

def chiusura_accettabile(turni, testo_corrente):
    """Decide se accettare una [DISCUSSIONE CHIUSA] proposta nel messaggio corrente.
    `turni` include GIÀ il messaggio corrente (è stato appena accodato dal motore).
    Accetta SOLO se entrambe le chat hanno >=2 interventi E nel messaggio corrente
    c'è un timbro d'uscita valido con oggetto.
    Ritorna (ok: bool, motivo: str). motivo serve per il log e per rimandare la chat."""
    n1, n2 = conta_interventi(turni)
    if n1 < 2 or n2 < 2:
        return False, f"attrito insufficiente: CHAT-1={n1}, CHAT-2={n2} (servono >=2 per lato)"
    timbro = estrai_timbro(testo_corrente)
    if timbro is None:
        return False, "manca [DISACCORDO REGISTRATO: ...] o [CONVERGENZA GENUINA: ...] con oggetto"
    if timbro["tipo"] == "ambiguo":
        # entrambi i timbri opposti: chiudiamo (le condizioni ci sono) ma marchiamo l'anomalia
        return True, f"ok ma ANOMALIA: presenti entrambi i timbri opposti — {timbro['oggetto']}"
    return True, f"ok ({timbro['tipo']}: {timbro['oggetto']})"


# --- Lettura argomento + lenti (C-seme) -------------------------------------
# argomento.txt può avere tre forme, tutte valide:
#   1) VECCHIO formato: testo nudo, nessun marcatore (handoff puro o domanda secca).
#   2) NUOVO senza lenti: c'è [ARGOMENTO] ma niente [LENTE-1]/[LENTE-2].
#   3) NUOVO con lenti: [ARGOMENTO] + [LENTE-1] (la scomoda, attacca per prima) + [LENTE-2].
# Casi 1 e 2 -> il motore parte come oggi (nessuna lente). Caso "lente spaiata"
# (una sola lente, o una vuota) è ILLEGALE: degrado a nessuna lente, ma con una NOTA
# di anomalia, così la chat-3 sa che le lenti coniate non sono arrivate.

_RE_SEZIONE = re.compile(r'^[ \t]*\[\s*(ARGOMENTO|LENTE-1|LENTE-2)\s*\][ \t]*$',
                         re.IGNORECASE | re.MULTILINE)

def leggi_argomento_e_lenti(testo):
    """Ritorna (argomento, lente1, lente2, nota). lente1/lente2 sono None se assenti.
    nota è None se tutto regolare, oppure una stringa che segnala l'anomalia
    (es. lente spaiata) da esporre alla chat-3. argomento non è mai vuoto se il testo
    ha contenuto (nel vecchio formato è l'intero testo)."""
    if not testo or not testo.strip():
        return "", None, None, None

    # nessun marcatore -> VECCHIO formato: tutto il testo è l'argomento
    marcatori = list(_RE_SEZIONE.finditer(testo))
    if not marcatori:
        return testo.strip(), None, None, None

    # estraggo il contenuto di ogni sezione (dal fine-marcatore al marcatore successivo)
    sez = {}
    for i, m in enumerate(marcatori):
        nome = m.group(1).upper()
        start = m.end()
        end = marcatori[i + 1].start() if i + 1 < len(marcatori) else len(testo)
        sez[nome] = testo[start:end].strip()

    argomento = sez.get("ARGOMENTO", "").strip()
    if not argomento:
        # marcatori presenti ma argomento vuoto: degrado usando tutto il testo ripulito
        argomento = testo.strip()

    l1 = sez.get("LENTE-1") or None
    l2 = sez.get("LENTE-2") or None

    # lente spaiata: una c'è e l'altra no/vuota -> stato illegale, degrado SENZA lenti + nota
    if bool(l1) != bool(l2):
        manca = "LENTE-2" if l1 else "LENTE-1"
        nota = (f"lente spaiata: presente solo {'LENTE-1' if l1 else 'LENTE-2'}, manca {manca}. "
                f"Le lenti coniate dalla chat-3 NON sono arrivate ai dibattenti; dibattito "
                f"partito senza lenti.")
        return argomento, None, None, nota

    return argomento, l1, l2, None
