# multi-chat-debate

> Plugin per Claude Code che fa **dibattere due AI pari** su una tua decisione, mentre la chat con cui parli legge il confronto e ti dà il **verdetto**. Decidi sempre tu.

[![Guarda la demo](https://img.youtube.com/vi/urt0ttHnWBE/maxresdefault.jpg)](https://youtu.be/urt0ttHnWBE)

▶ **[Guarda la demo](https://youtu.be/urt0ttHnWBE)** — il dibattito live, in azione.

## Cos'è / Perché esiste

Una singola AI tende a **darti ragione**: le chiedi "conviene fare X?" e quasi sempre conferma X — non perché sia giusto, ma perché manca un vero contraddittorio.

Questo plugin nasce da un modo di lavorare fatto a mano: una chat che proponeva, e una seconda chat — con tutto il contesto — che faceva da **revisore critico**. Facevo da ponte copiando avanti e indietro: faticoso, ma le idee migliori venivano proprio da quel botta e risposta. A volte la revisora era d'accordo, a volte no: e il disaccordo era il punto.

Il plugin **toglie il ponte umano** e tiene il valore: due intelligenze **pari** si confrontano da sole, e una terza (la chat con cui parli) ne ricava una risposta tua. Serve quando hai una **decisione da stressare** prima di prenderla — quale approccio, come correggere un bug, se rifare un pezzo — e una sola opinione non basta.

## Caratteristiche principali

- **Due AI pari** che dibattono davvero: stesso ruolo, ognuna propone *e* critica; possono restare in disaccordo. Non sub-agenti subordinati.
- **Dissenso forzato**: il sistema impedisce l'accordo di facciata (lenti di partenza opposte, pavimento minimo di confronto, timbri d'uscita con motivazione).
- **Mantiene il contesto**: ciò che emerge parlando con te (scoperte, decisioni, vincoli) finisce in un *taccuino* e viene passato alle due AI, così discutono sapendo tutto.
- **Verdetto operativo**: la chat con cui parli digerisce il confronto e ti dà una risposta secca — cosa fare e cosa non fare — come idea sua, non come cronaca.
- **Diretta**: vedi in una finestrella cosa fa ogni chat in tempo reale (cosa legge, cosa cerca).
- **Lavori senza interruzioni**: lanci il dibattito quando vuoi (a parola), continui a chattare mentre le due discutono, e a fine la chat si risveglia da sola col verdetto.
- **Le due AI investigano ma non toccano nulla**: leggono file e `git log`, mai scrivono/cancellano (permessi configurabili). Ogni azione resta tua.

## Come funziona

Tre chat, stesso punto di partenza:

- **CHAT-1 e CHAT-2** — due pari che dibattono col protocollo dei "timbri" (`[DISCUSSIONE APERTA]`/`[CHIUSA]`), investigando i file del progetto. Per chiudere devono aver davvero litigato (almeno 2 interventi a testa) e dichiarare *su cosa* hanno divergito o perché convergono — così il confronto è verificabile, non teatro.
- **CHAT-3 (la chat con cui parli)** — il coordinatore. Lavora normale con te; quando glielo chiedi manda l'argomento a dibattito, osserva il confronto, e ne ricava il **verdetto** rispondendo alla tua domanda. È l'unica che può operare, e solo dopo il tuo OK.

> Sotto il cofano: un motore Python (`bin/`) lancia CHAT-1/CHAT-2 come sessioni `claude -p` persistenti (`--resume`), gestisce turni e dissenso, e scrive il dibattito live in una pagina HTML. Tu non lo lanci a mano: ci pensa la skill.

## Requisiti

- Claude Code CLI (`claude` deve rispondere a `claude -p "test"`)
- Python 3
- un browser (Chrome/Edge per la finestrella live; fallback al browser di sistema)
- **(consigliato) il plugin handoff** — per dare il contesto del progetto con `/handoff:resume`:
  ```
  /plugin marketplace add willseltzer/claude-handoff
  /plugin install handoff@handoff-marketplace
  ```

## Installazione

Dentro Claude Code:
```
/plugin marketplace add Axagon79/multi-chat-debate
/plugin install multi-chat-debate@multi-chat-debate
```
Poi `/reload-plugins` (se richiesto). Niente cartelle da copiare a mano.

## Uso

I tre comandi:
- **`/debate`** — entra in modalità dibattito (poi lavori normale; lanci il confronto a parola).
- **`/debate-reset`** — azzera memoria delle due chat e taccuino di questa conversazione.
- **`/debate-context`** — apre il taccuino del contesto nell'editor (lo leggi/modifichi a mano).

Flusso tipico:
1. `/debate` nel tuo progetto. (Opzionale: `/handoff:resume` per il contesto del progetto.)
2. Lavori normalmente con la chat: discuti, leggi file, ragioni.
3. Quando vuoi il confronto, lo lanci **tu**, a parola: *"mandalo a dibattito"*, *"interroghiamo"*, *"analizziamo con le due chat"*. Puoi dire anche cosa mandare (*"solo quest'ultimo pezzo"*).
4. Si apre la finestrella: le due AI dibattono investigando i file. **Tu intanto continui a chattare.**
5. A fine, la chat si **risveglia da sola** e ti dà il verdetto. Agisce solo dopo il tuo OK.

## Configurazione

**Permessi delle due chat** (`bin/permessi.txt`, a semaforo — lo editi tu):
- 🟢 **VERDE** — sola lettura (file, `git log`/`diff`/`status`). Attivo di default.
- 🟡 **GIALLO** — lettura sensibile/specifica (database, rete). Spento, lo attivi tu.
- 🔴 **ROSSO** — scrive/modifica/cancella/pubblica. Spento. **Puoi** attivarlo, ma le chat potrebbero cambiare codice o cancellare file da sole: il plugin non te lo impedisce, ti avvisa.

**Directory del progetto**: alla prima volta la chat ti chiede da quale cartella far investigare le due AI (così leggono i file giusti). La ricorda per la conversazione; `nessuna` = dibattito teorico senza codice.

**Taccuino del contesto**: mentre parli, la chat annota in automatico i momenti importanti sotto 10 marker (`SCOPERTA`, `CONTRADDIZIONE`, `IDEA`, `SOLUZIONE`, `APERTO`, `DA-APPROFONDIRE`, `DECISIONE`, `TRAPPOLA`, `VINCOLO`, `DUBBIO`) — una riga col succo + orario. Al dibattito le assembla in un racconto cronologico e lo passa alle due AI. Lo gestisci a voce (elenca/togli/correggi) o a mano con `/debate-context` (puoi anche incollarci pezzi di un handoff o note).

**Memoria**: le due chat ricordano i dibattiti precedenti **della stessa conversazione** (file `bin/sessioni-<id>.json`). Una conversazione nuova riparte pulita. `/debate-reset` azzera tutto.

**Contatori**: in fondo alla finestrella, token e costo di questo dibattito e totale della conversazione (il costo è l'equivalente calcolato da Claude Code per il modello in uso).

## Esempi

> *"Nel Pattern Creator i pronostici multi-sistema vanno mostrati come una voce sola o separati?"*

Lavori col tuo progetto, poi: *"mandalo a dibattito"*. Le due AI aprono `tag_concordanza_pme.py`, una sostiene che il flag è un'etichetta fragile (campione piccolo), l'altra difende il segnale; convergono dopo essersi confrontate sui numeri reali. La chat ti risponde secca: *"Una voce sola, col diamante mostrato solo sopra una soglia di partite."*

## FAQ / Problemi noti

- **Una AI sola non basta?** Tende a confermare la tua tesi. Qui due pari possono contraddirsi, e una terza giudica — è il contraddittorio che manca a una chat sola, ai sub-agenti (esecutori, non pari) e alla code-review (a valle, sul codice già scritto; il dibattito è a monte, sulla scelta).
- **Le due chat possono inventare dati?** Possono solo leggere; nella finestrella vedi cosa aprono davvero (anche i tentativi falliti), così il confronto è tracciabile.
- **Il dibattito non parte/si interrompe?** Se una chat supera il tempo limite (investigazione lunga) il dibattito si chiude come "interrotto" senza bloccare nulla. Se la finestrella resta vuota, la porta era occupata: il motore ne sceglie un'altra da solo.
- **Limite tecnico noto**: la chat dell'estensione non si "sveglia" da un comando esterno; il risveglio a fine dibattito funziona perché lancia il motore come task agganciato a sé.

## Contribuire

Progetto personale. Per ora non sono aperti contributi esterni.

## Licenza

Tutti i diritti riservati — © Axagon79. (Licenza da definire in caso di pubblicazione.)

## Crediti

- **[claude-handoff](https://github.com/willseltzer/claude-handoff)** di *willseltzer* — plugin consigliato per il contesto del progetto, e ispirazione per la struttura del marketplace.
- Costruito su **Claude Code** (Anthropic).
- Autore: **Axagon79**.
