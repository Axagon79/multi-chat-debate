# Handoff: multi-chat-debate (plugin Claude Code)

**Generated**: 2026-06-02
**Branch**: main
**Repo locale**: `C:\progetto multichat debater\multi-chat-debate`
**GitHub**: https://github.com/Axagon79/multi-chat-debate (privato)
**Status**: In Progress — proof-of-concept FUNZIONANTE e pubblicato come plugin installabile. Da affinare i prompt.

> Questo handoff riguarda SOLO il progetto **multi-chat-debate**. Niente a che vedere con AI Simulator / Pattern Creator (quello ha un suo handoff nel vault).

## Goal

Un **plugin Claude Code** open source che fa **dibattere due AI pari** (una propositiva, una avvocato del diavolo) su una decisione, mentre una **terza chat operativa** (il coordinatore, quella con cui parla l'utente) legge il confronto e dà il **verdetto** rispondendo alla domanda iniziale. La decisione finale resta SEMPRE dell'utente. L'utente vede il dibattito **in diretta** in una finestrella browser.

## Da dove nasce (contesto)

Nato da un "sistema a doppia chat" usato a mano: una chat opera, l'altra rivede, l'utente fa da ponte copiando-incollando tra le due. Faticoso (l'utente ha ADHD, il ponte manuale stanca). L'obiettivo: togliere il ponte umano lasciando il valore — il confronto critico tra due intelligenze pari. Idea madre registrata anche in `g:\AI_Simulator_vault\IDEE.md` ("Multi-chat — dibattito tra pari").

## Completed

- [x] **Campanello** (`campanello.py`, `campanello_v2.py`): uno script Python sorveglia un file; quando cambia, chiama `claude -p` da solo e scrive la risposta nel file. Risolve il limite "una chat idle non si auto-sveglia".
- [x] **Dibattito a due** (`dibattito.py`): due Claude con ruoli diversi dibattono, gestiti dal protocollo dei timbri `[DISCUSSIONE APERTA]`/`[DISCUSSIONE CHIUSA]`. Stop automatico a convergenza.
- [x] **Chat persistenti** (`bin/dibattito_persistente.py`): usa `claude --resume <session_id> -p` → le tre chat RICORDANO i turni e il contesto (verificato: `--resume` mantiene la memoria anche in `-p`).
- [x] **Interfaccia live** (`bin/dibattito.html`): finestrella browser con bolle colorate (CHAT-1 blu sx, CHAT-2 rosa dx, GIUDICE bolla dorata), timbri, badge stato, animazione "sta scrivendo". Si apre come finestra piccola (Chrome/Edge `--app`, non copre VS Code). Serve un mini-server locale interno (il browser blocca `fetch` su `file://`).
- [x] **Chat-3 giudice**: legge il dibattito e RISPONDE alla domanda iniziale (non riassume il percorso). Tratta il dibattito come il pensiero di UNA persona che si è contraddetta; non cita CHAT-1/CHAT-2; può dissentire.
- [x] **Plugin installabile** (`.claude-plugin/plugin.json` + `marketplace.json`, skill in `skills/dibattito/SKILL.md`, script in `bin/`): installabile in 2 comandi. **TESTATO DAL VIVO: funziona.**
- [x] Messaggio d'apertura skill corto e generico: *"Modalità dibattito attiva. Inserisci la skill handoff, oppure comincia la chat."*

## Not Yet Done (prossimi passi, in ordine di priorità)

- [ ] **Affinare il prompt della Chat-3 (coordinatore)** — è il punto più importante. Deve distinguere:
  - richiesta **fattuale** (es. "controlla nel file X se c'è Y") → risponde diretta, NIENTE dibattito;
  - **decisione opinabile** (es. "conviene rifare l'architettura?") → avvia/propone il dibattito.
- [ ] **Chat-3 proattiva**: quando arriva una decisione spinosa, è LEI a proporre *"vuoi che la mandi a dibattito?"* (non l'utente a doverlo ricordare). Calibrare: non proporlo troppo spesso (fastidioso).
- [ ] Affinare i ruoli/prompt dei due dibattenti.
- [ ] Indicatore "sta valutando" anche per il giudice (cosmetico, bassa priorità — l'utente ha detto che la coreografia ora non interessa).
- [ ] Test reale del dibattito end-to-end CON contesto handoff caricato.

## Failed Approaches (NON ripetere)

- **`fetch()` su `file://`**: la pagina HTML aperta come file locale NON può leggere il JSON (i browser lo bloccano per sicurezza). → Risolto con un **mini-server locale** dentro lo script (`http://localhost:8777`).
- **`subprocess` di `claude` senza `shell=True` su Windows**: `[WinError 2] Impossibile trovare il file`. `claude` è uno script npm, non un .exe. → `shell=True`.
- **Prompt passato come argomento CLI lungo**: si spezzava, Claude riceveva il messaggio monco. → Passare il prompt via **stdin** (`input=...`), non come arg. + `encoding="utf-8"` per gli accenti.
- **`hasLow && hasRealTip` slegati** (era nel progetto AI Simulator, NON qui — ignorare).
- **Refresh del marketplace ≠ aggiornare il plugin installato**: dopo aver modificato la skill e pushato, fare solo "refresh/update marketplace" NON aggiorna la copia installata (resta in cache la vecchia). → **Disinstallare e reinstallare** il plugin forza la versione nuova. Verificato.
- **`schema marketplace.json` inventato**: il primo `marketplace.json` (con `marketplaceUrl` e `source: "."`) dava `owner: expected object, received undefined`. → Copiato lo schema REALE da un marketplace funzionante (claude-handoff): serve `owner.name`, `metadata.description`, `plugins[].source` come oggetto `{source:'github', repo:'...'}`.

## Key Decisions

| Decisione | Rationale |
|-----------|-----------|
| Due AI **pari**, non sub-agenti | Il sub-agente è un servo che esegue e muore; servono due pari che dibattono e possono non essere d'accordo |
| Protocollo **timbri** ([APERTA]/[CHIUSA]) | Sono le chat stesse a decidere quando hanno finito, non un contatore di turni |
| Chi riceve proposta di chiusura, se d'accordo mette **direttamente** [CHIUSA] | Evita loop infinito di conferme |
| Chat persistenti via **`--resume`** | Le chat ricordano contesto e dibattiti precedenti; il contesto si carica una volta sola |
| Giudice risponde alla **domanda iniziale**, non riassume il dibattito | Per l'utente le due chat sono il suo stesso ragionamento contraddittorio; vuole la risposta, non la cronaca |
| Distribuito come **plugin** (non copia cartelle) | Installazione in 2 comandi, niente smanettamenti manuali |
| Handoff **opzionale/consigliato**, non obbligatorio | Il dibattito parte anche da zero su domande nuove senza contesto |

## Current State

**Working**: tutto il flusso proof-of-concept. Plugin installato e testato dal vivo: `/dibattito` parte, chiede l'argomento, il dibattito gira con interfaccia live, il giudice dà il verdetto.

**Da migliorare (non rotto, ma grezzo)**: i prompt — soprattutto quello della Chat-3, che oggi avvia sempre il dibattito invece di distinguere fatto vs decisione.

**Uncommitted Changes**: nessuna (repo pulito, tutto pushato, ultimo commit `52bbc06`).

## Files to Know

| File | Perché |
|------|--------|
| `skills/dibattito/SKILL.md` | **Il cuore da affinare.** Istruzioni della Chat-3 coordinatore. Qui va aggiunto il criterio fatto-vs-decisione e la proattività. |
| `bin/dibattito_persistente.py` | Motore: chat persistenti via `--resume`, dibattito + giudice, output su `dibattito.json`. Contiene `ARGOMENTO`, `MAX_TURNI`, i ruoli, e il prompt del giudice (`prompt_g`). |
| `bin/dibattito.html` | Interfaccia live (bolle, ruoli, animazioni). |
| `.claude-plugin/plugin.json` | Manifest plugin. |
| `.claude-plugin/marketplace.json` | Catalogo (schema: owner.name + plugins[].source oggetto). |
| `README.md` | Installazione (2 comandi), uso, scoperte tecniche. |

## Code Context

**Protocollo timbri** (nel prompt dei dibattenti):
```
Alla fine di ogni messaggio: [DISCUSSIONE APERTA] o [DISCUSSIONE CHIUSA],
preceduto da "Consideri questa discussione chiusa o aperta?".
Chi riceve proposta di chiusura e concorda → mette direttamente [DISCUSSIONE CHIUSA].
```

**Chiamata persistente** (`bin/dibattito_persistente.py`, funzione `chiama`):
```python
# prima volta: claude -p --output-format json  → cattura data["session_id"]
# volte dopo:  claude --resume <session_id> -p --output-format json  (ricorda tutto)
# Windows: shell=True, prompt via input=..., encoding="utf-8"
```

**Verdetto del giudice** (idea chiave del prompt): "Quello sotto NON è un dialogo tra due persone, è il ragionamento di UNA persona che si è contraddetta. Ignora CHAT-1/CHAT-2. RISPONDI DIRETTAMENTE alla DOMANDA INIZIALE, non commentare il percorso."

## Resume Instructions

1. `cd "C:\progetto multichat debater\multi-chat-debate"`, apri Claude Code lì.
2. Per provare il dibattito: `python bin/dibattito_persistente.py` (apre la finestrella, fa girare un dibattito di prova sull'argomento hardcoded in `ARGOMENTO`).
   - Atteso: finestrella browser con le bolle che compaiono, convergenza, bolla dorata del giudice.
   - Se la finestra resta vuota: il mini-server non è partito o la porta 8777 è occupata.
3. **Prossimo lavoro = affinare `skills/dibattito/SKILL.md`**: aggiungere il criterio per cui la Chat-3 NON avvia il dibattito su richieste fattuali, e propone (non impone) il dibattito sulle decisioni opinabili.
4. Dopo ogni modifica alla skill: per vederla aggiornata sul plugin installato, **disinstalla e reinstalla** il plugin (il refresh del marketplace non basta).

## Setup Required

- Claude Code CLI (`claude -p "test"` deve rispondere).
- Python 3.
- Browser Chrome/Edge (per la finestrella `--app`; fallback al browser di sistema).
- Plugin handoff **consigliato** (non obbligatorio): `/plugin marketplace add willseltzer/claude-handoff` + `/plugin install handoff@handoff-marketplace`.

## Installazione del plugin (per l'utente finale)

```
/plugin marketplace add Axagon79/multi-chat-debate
/plugin install multi-chat-debate@multi-chat-debate
/reload-plugins
```
Poi `/dibattito` in una chat.

## Warnings

- **`/dibattito` (corto) = versione giusta.** Il nome lungo `/multi-chat-debate:dibattito` può dare una versione vecchia cachata.
- **Dopo modifiche alla skill**: refresh marketplace NON aggiorna il plugin installato. Disinstalla + reinstalla.
- **shell=True + stdin + utf-8** sono obbligatori per chiamare `claude` da Python su Windows. Non toglierli.
- Le chat dibattenti possono solo proporre/dibattere, MAI eseguire. La Chat-3 dà il verdetto ma agisce solo dopo OK utente. La decisione è sempre dell'utente.
