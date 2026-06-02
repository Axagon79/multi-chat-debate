# multi-chat-debate

**Un plugin per Claude Code che fa dibattere due AI pari su una tua decisione, mentre la chat
con cui parli legge il confronto e ti dà il verdetto.** Le due AI non eseguono nulla: discutono,
si contraddicono, investigano il codice. Tu vedi il dibattito in diretta in una finestrella e
**decidi sempre tu** alla fine.

## Perché esiste (cosa risolve)

Nasce da un modo di lavorare fatto a mano: una chat operativa che propone, e una seconda chat —
con tutto il contesto del progetto — che fa da **revisore critico**. L'utente faceva da ponte,
copiando avanti e indietro tra le due: faticoso, ma le idee migliori venivano proprio da quel
botta e risposta. A volte la revisora era d'accordo, a volte no — e il disaccordo era il punto.

Questo plugin **toglie il ponte umano** e tiene il valore: due intelligenze **pari** che si
confrontano da sole, e una terza che sintetizza la risposta per te. Serve quando hai una
**decisione da stressare** prima di prenderla — quale approccio scegliere, come correggere un
bug, se rifare un pezzo — e una sola opinione non ti basta.

## Cosa risolve che gli altri strumenti non risolvono

Il problema è concreto: **una singola AI tende a darti ragione.** Le chiedi "conviene fare X?" e
quasi sempre conferma X — non perché sia giusto, ma perché manca un vero contraddittorio. Gli
strumenti esistenti non colmano questo:

- **Una sola chat** (anche bravissima): è una voce sola. Se sbaglia angolo, ci sbatti insieme;
  non c'è nessuno che la contraddica davvero.
- **I sub-agenti** di Claude Code: sono *esecutori* — ricevono un compito, lo svolgono e
  spariscono. Sono subordinati, non **pari**: non sono fatti per dissentire dal coordinatore o
  tra loro. Qui invece le due AI hanno lo stesso rango e possono restare in disaccordo.
- **Strumenti di code review** (incluso `/code-review`): ottimi per trovare bug in un diff già
  scritto, ma rispondono a "questo codice è giusto?", non a "**quale dei due approcci conviene
  prima** di scriverlo?". Sono a valle; il dibattito è a monte, sulla decisione.

In una riga: questo plugin produce un **disaccordo strutturato tra pari** prima di agire — la
cosa che una chat sola, i sub-agenti e i revisori, ciascuno per un motivo diverso, non danno.

## Come funziona (le tre chat)

- **CHAT-1 e CHAT-2** — due AI **pari**, stesso ruolo: ognuna propone la sua posizione **e**
  cerca i punti deboli dell'altra. Cambiano idea solo se convinte davvero, non per cortesia.
  Dibattono finché convergono (protocollo dei "timbri" `[DISCUSSIONE APERTA]`/`[CHIUSA]`).
  Possono **leggere e investigare** (file, `git log`...), ma **non** scrivere/modificare/cancellare.
- **CHAT-3 (la chat con cui parli)** — è il **coordinatore**: lavora normale con te, e quando
  glielo chiedi manda l'argomento a dibattito, legge il confronto e ti dà il **verdetto**
  rispondendo direttamente alla tua domanda. È l'unica che può operare (codice, commit) — e
  **solo dopo il tuo OK**.

Le due AI ricordano i dibattiti precedenti **della stessa conversazione** (vedi *Memoria*), e
non partono mai un'azione operativa: la decisione finale è sempre tua.

> Sotto il cofano: un piccolo motore Python (`bin/`) lancia CHAT-1/CHAT-2 come sessioni
> `claude -p` persistenti (`--resume`), gestisce i turni e scrive il dibattito live in una
> pagina HTML. Tu non lo lanci a mano: ci pensa la skill.

## Requisiti

- Claude Code CLI (`claude` deve rispondere a `claude -p "test"`)
- Python 3
- un browser (Chrome/Edge per la finestrella live; fallback al browser di sistema)

## Installazione

**(consigliato) il plugin handoff** — serve per dare alle chat il contesto del progetto con
`/handoff:resume` prima del dibattito. Senza, puoi comunque dibattere fornendo solo l'argomento,
ma le AI non conosceranno il progetto. Si installa così:
```
/plugin marketplace add willseltzer/claude-handoff
/plugin install handoff@handoff-marketplace
```

### Il plugin — DUE comandi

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

Il prodotto vero (quello che usi):
- `bin/dibattito_persistente.py` — il motore: due chat pari **persistenti** via `claude --resume` (ricordano turni e dibattiti passati), output live su `dibattito.json`. Legge `handoff.txt`/`argomento.txt` (contesto), `sessioni-<id>.json` (memoria per conversazione), `permessi.txt` (cosa possono fare le chat).
- `bin/permessi.txt` — semaforo dei permessi delle due chat (verde/giallo/rosso). Lo editi tu.
- `bin/dibattito.html` — interfaccia live (bolle, timbri, "sta scrivendo"; si chiude a fine dibattito).
- `skills/dibattito/SKILL.md` — la skill principale `/dibattito`.
- `skills/dibattito-reset/SKILL.md` — comando `/dibattito-reset` per azzerare la memoria della conversazione.

Reperti storici (proof-of-concept iniziali, non usati dal plugin):
- `bin/dibattito_live.py` — variante con giudice via `claude -p` (chat non persistenti).
- `bin/dibattito.py` — prima versione testo base (output a terminale + VS Code).
- `bin/campanello.py` / `bin/campanello_v2.py` — i primi esperimenti del "campanello" (uno script che sveglia Claude quando un file cambia).

## Scoperte tecniche (validate)

- `claude -p` può essere chiamato da uno script: una chat nasce, risponde, muore.
- `claude --resume <session_id> -p "..."` **mantiene la memoria** anche in modalità `-p` → chat persistenti.
- Un browser blocca `fetch()` su `file://` → serve un mini-server locale (incluso nello script) per la pagina live.
- Una chat Claude Code idle **non si auto-sveglia** da evento esterno: serve uno script esterno (il "campanello") che la richiami.

## Principio invalicabile

Le sessioni nel ponte possono solo **proporre, analizzare, dibattere** — mai decidere o eseguire da sole. Ogni azione operativa (codice, commit) parte solo da **OK esplicito dell'umano**, che può intervenire in qualsiasi momento per ribaltare un accordo tra le chat.
