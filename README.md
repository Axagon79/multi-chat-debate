# multi-chat-debate

Far **dibattere tra loro due (o più) sessioni Claude Code** tramite un file condiviso, con un **ponte Python** che le sveglia in automatico quando il file cambia. L'obiettivo: due intelligenze **pari** che si confrontano criticamente su un problema — possono non essere d'accordo, fare ricerca, ribattersi — finché convergono su una soluzione migliore. **La decisione finale resta sempre dell'umano.**

> Stato: **prototipo / proof-of-concept**. Funziona il "campanello" (lo script sente il file cambiare e chiama Claude da solo). Il sistema completo multi-chat con ruoli è in costruzione.

## L'idea in breve

- Le sessioni Claude Code sono separate e non si vedono in tempo reale: comunicano solo via **file condiviso** (es. `PONTE.md`).
- Problema: una sessione ferma non si "sveglia" da sola quando il file cambia (limite nativo di Claude Code).
- Soluzione: un **ponte Python** sorveglia il file; quando cambia, chiama `claude -p` passandogli il contenuto e scrive la risposta nel file. È il "campanello" che dà il colpetto al posto dell'umano.

## Cosa c'è ora (proof-of-concept)

- `campanello.py` — versione minima: sorveglia `PONTE.md` e stampa quando cambia. Prova che lo script "sente" le modifiche.
- `campanello_v2.py` — versione che, quando il file cambia e l'ultima riga è marcata `[UTENTE]`, **chiama Claude** (`claude -p` via stdin, UTF-8), ne riceve la risposta e la **scrive nel file** marcata `[CLAUDE]`.
- `dibattito.py` — **dibattito a due**: due Claude con ruoli diversi (PRO / avvocato del diavolo) dibattono su un argomento condiviso, gestiti dal **protocollo dei timbri** `[DISCUSSIONE APERTA]`/`[DISCUSSIONE CHIUSA]`. Si ferma da solo quando convergono.

### Protocollo del dibattito (timbri)
- Ogni risposta finisce con un timbro: `[DISCUSSIONE APERTA]` o `[DISCUSSIONE CHIUSA]`, preceduto dalla domanda "consideri questa discussione chiusa o aperta?".
- Chi riceve una proposta di chiusura, se d'accordo, mette **direttamente** `[DISCUSSIONE CHIUSA]` (niente loop di conferme).
- APERTA → l'altro ribatte. CHIUSA → stop, il risultato va al coordinatore (Chat-3).

### Test riuscito (01/06/2026)
Dibattito reale su una domanda del progetto (come mostrare i pronostici "multi-sistema"). 4 turni: il PRO propone un badge di forza → lo SCETTICO trova il difetto (campione troppo piccolo per giustificare il claim) → il PRO cambia idea → convergono su una soluzione **migliore di quella iniziale** (una voce + tooltip descrittivo + logging del dato + soglia di successo fissata in anticipo). Stop automatico via timbro CHIUSA.

### Provato e funzionante
- ✅ Lo script sente il cambiamento del file.
- ✅ Chiama `claude` dalla CLI da solo.
- ✅ Claude legge il messaggio e risponde nel merito.
- ✅ La risposta torna nel file (accenti/UTF-8 ok).

### Da fare
- Dibattito a **due sessioni** che si rispondono a turno (non un solo Claude che risponde all'utente).
- Ruoli (Operativa che esegue / Revisore che critica); coordinatore che presenta il risultato all'umano.
- Anti-loop robusto, gestione turni, stop alla convergenza.
- Packaging come prodotto installabile (slash command / skill).

## Requisiti

- Python 3
- Claude Code CLI (`claude`) installato e autenticato (`claude -p "test"` deve rispondere).

## Uso (proof-of-concept)

```
python campanello_v2.py
```
Poi, da un'altra finestra, aggiungi a `PONTE.md` una riga che inizia con `[UTENTE]` e salva. Lo script chiamerà Claude e scriverà la risposta `[CLAUDE]` nel file.

## Installazione (skill `/dibattito`)

Il prodotto vero è una **skill** di Claude Code: apri una chat, digiti `/dibattito`, e quella chat diventa il **coordinatore operativo** (Chat-3) che orchestra il dibattito tra due AI pari e poi dà il verdetto / agisce.

**Requisiti**:
- Claude Code CLI (`claude` deve rispondere a `claude -p "test"`)
- Python 3
- un browser (Chrome/Edge per la finestrella live; fallback al browser di sistema)
- **(consigliato) il plugin handoff** — serve per dare alla chat il contesto del progetto con `/handoff:resume` prima del dibattito. Senza, puoi comunque dibattere fornendo solo l'argomento, ma le AI non conosceranno il progetto. Si installa così:
  ```
  /plugin marketplace add willseltzer/claude-handoff
  /plugin install handoff@handoff-marketplace
  ```

### Installazione — DUE comandi

Dentro Claude Code, digita:

```
/plugin marketplace add Axagon79/multi-chat-debate
/plugin install multi-chat-debate@multi-chat-debate
```

Poi `/reload-plugins` (se richiesto) e la skill è pronta. **Niente cartelle da copiare a mano.**

> È un **plugin** Claude Code: `.claude-plugin/plugin.json` + `marketplace.json`, skill in `skills/`, script motore in `bin/` (nel PATH durante l'esecuzione).

**Uso**:
1. Apri Claude Code nel tuo progetto.
2. `/dibattito` → la chat apre la modalità dibattito.
3. **A chat pulita**, due strade:
   - **`/handoff:resume`** → le tre chat dibatteranno conoscendo il contesto del progetto;
   - **scrivi direttamente la domanda** → si dibatte su quella (l'handoff è opzionale).
4. Si apre una finestrella live: due AI **pari** dibattono (stesso ruolo: ognuna propone e critica) col protocollo dei timbri.
5. A convergenza, la chat (coordinatore) ti dà il **verdetto** rispondendo alla tua domanda — e agisce solo dopo il tuo OK.

> **Dove cerca l'handoff:** il plugin cerca `HANDOFF.md` nella cartella di lavoro corrente; se
> il tuo `HANDOFF.md` si trova in un ambiente personalizzato, indica il percorso. Se ne trova
> più di uno, te li elenca con un mini-riassunto e scegli tu quale usare. L'handoff va inserito
> **a chat pulita**: se hai già scritto un argomento a mano, il dibattito parte su quello.

> **Come lanci il dibattito:** dopo `/dibattito`, la chat lavora normale e **non** ti propone
> il confronto a ogni messaggio. Sei tu a chiederlo quando vuoi, con una parola o una frase
> come `dibattito`, `interroghiamo`, `mandalo a dibattito`, `analizziamo con le due chat`.
> Puoi anche dire cosa mandare: *"metti a confronto solo quest'ultimo pezzo"* o *"valutiamo
> anche questa mia idea"* — la chat confeziona l'argomento giusto da dare alle due AI.

## Memoria delle due chat

CHAT-1 e CHAT-2 **ricordano i dibattiti precedenti della stessa conversazione**. La memoria è
**legata alla chat con cui parli** (la chat-3): ogni conversazione ha il suo file
`bin/sessioni-<id>.json`, ripreso con `claude --resume` a ogni nuovo dibattito.
- **Stessa chat**, cambi argomento → le due AI ricordano i dibattiti precedenti (il contesto
  non si perde, puoi tornare su un tema vecchio).
- **Chat nuova** (riapri Claude Code e rilanci `/dibattito`) → le due AI ripartono **pulite**,
  senza il contesto della conversazione precedente.

Il processo può chiudersi: la memoria vive nel file (e nelle sessioni salvate da Claude sul tuo
disco). I file `bin/sessioni-*.json` sono personali e **non** vengono versionati.

Per **azzerare** la memoria di questa conversazione (ricominciare con chat pulite): comando
`/dibattito-reset`. Cancella solo il file di memoria di questa chat; le altre conversazioni e le
sessioni salvate sul disco restano intatte.

## Permessi delle due chat (cosa possono fare)

Le due chat servono a **discutere**: di default possono solo **leggere e investigare** (file,
ricerche, `git log`/`diff`/`status`...). Non possono scrivere, modificare o cancellare. Il
verdetto e le azioni restano alla chat operativa (quella con cui parli), e solo col tuo OK.

Cosa è permesso lo decidi **tu** nel file `bin/permessi.txt`, organizzato a semaforo:
- 🟢 **VERDE** — sola lettura, sicuro. Attivo di default.
- 🟡 **GIALLO** — lettura sensibile/specifica del tuo ambiente (database, rete). Spento di
  default: lo attivi tu adattandolo al tuo setup.
- 🔴 **ROSSO** — scrive/modifica/cancella/pubblica. Spento di default. **Puoi** attivarlo, ma
  con questi comandi le chat possono cambiare codice, cancellare file o fare push **da sole**:
  attivalo solo se sai cosa fai. Il plugin non te lo impedisce — ti avvisa.

Per attivare/disattivare una voce: togli o rimetti il `#` davanti, nel file `bin/permessi.txt`.

## File del progetto

- `dibattito_persistente.py` — motore: due chat pari **persistenti** via `claude --resume` (ricordano turni e dibattiti passati), output live su `dibattito.json`. Legge `handoff.txt`/`argomento.txt` (contesto), `sessioni.json` (memoria), `permessi.txt` (cosa possono fare le chat).
- `permessi.txt` — semaforo dei permessi delle due chat (verde/giallo/rosso). Lo editi tu.
- `dibattito_live.py` — variante con giudice via `claude -p` (chat non persistenti).
- `dibattito.py` — versione testo base (output a terminale + VS Code).
- `dibattito.html` — interfaccia live (bolle, timbri, "sta scrivendo"; si chiude a fine dibattito).
- `campanello.py` / `campanello_v2.py` — i proof-of-concept iniziali del "campanello".
- `skills/dibattito/SKILL.md` — la skill principale per Claude Code.
- `skills/dibattito-reset/SKILL.md` — comando `/dibattito-reset` per azzerare la memoria delle chat.

## Scoperte tecniche (validate)

- `claude -p` può essere chiamato da uno script: una chat nasce, risponde, muore.
- `claude --resume <session_id> -p "..."` **mantiene la memoria** anche in modalità `-p` → chat persistenti.
- Un browser blocca `fetch()` su `file://` → serve un mini-server locale (incluso nello script) per la pagina live.
- Una chat Claude Code idle **non si auto-sveglia** da evento esterno: serve uno script esterno (il "campanello") che la richiami.

## Principio invalicabile

Le sessioni nel ponte possono solo **proporre, analizzare, dibattere** — mai decidere o eseguire da sole. Ogni azione operativa (codice, commit) parte solo da **OK esplicito dell'umano**, che può intervenire in qualsiasi momento per ribaltare un accordo tra le chat.
