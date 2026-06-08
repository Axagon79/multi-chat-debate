---
name: debate-context
description: Apre nell'editor il taccuino del contesto della conversazione corrente, così l'utente può leggerlo e modificarlo a mano (aggiungere, togliere, correggere righe). Il taccuino è la memoria compressa che viene passata alle due chat del dibattito. Usa quando l'utente vuole vedere o sistemare a mano cosa è stato annotato.
---

# Skill: /debate-context

Apre **nell'editor** il taccuino del contesto di QUESTA conversazione, così l'utente lo vede e
lo modifica direttamente: aggiunge righe, ne toglie, corregge. È la "chat compressa" (le voci
marcate) che al dibattito viene assemblata e passata alle due chat.

## Quale file

Il taccuino vive nella cartella `bin/` del plugin (dove sta `dibattito_persistente.py`) e si
chiama `taccuino-<id>.md`, dove `<id>` è il valore della variabile d'ambiente
`CLAUDE_CODE_SESSION_ID` (l'id di questa conversazione). È il file della chat corrente: ogni
conversazione ha il suo.

> Apri il **taccuino** (`taccuino-<id>.md`), NON `contesto.txt`: quest'ultimo è solo l'assemblato
> che il dibattito rigenera ogni volta dal taccuino, quindi modificarlo a mano sarebbe inutile.
> La fonte vera, da editare, è il taccuino.

## Cosa fa

1. Ricava il percorso: leggi `CLAUDE_CODE_SESSION_ID`, costruisci
   `<bin>/taccuino-<id-ripulito>.md` (tieni solo lettere/numeri/`-`/`_` dall'id).
2. Se il file **non esiste ancora** (nessuna annotazione finora), **crealo vuoto** con una riga
   guida in cima, così l'utente ha qualcosa da editare:
   > `# Taccuino del contesto — una riga per voce, formato:  - [data ora] [MARKER] testo`
3. **Aprilo nell'editor — OBBLIGATORIO eseguire l'apertura, non fermarti.** Procedura ESATTA:
   a) Lancia SUBITO con Bash: `code "<percorso assoluto>"` (apre il file in VS Code). Questo è
      il metodo PRINCIPALE e quasi sempre funziona: usalo per primo, sempre.
   b) Solo se `code` dà errore (exit code ≠ 0), prova il tool `openFile` dell'IDE sul percorso.
   c) In OGNI caso, dopo aver tentato l'apertura, mostra all'utente il percorso assoluto in un
      blocco di codice copiabile (così, se l'apertura automatica non si vede, può aprirlo a mano)
      e conferma a parole che il file è stato aperto / dove si trova.
   NON limitarti a "provare in silenzio": devi SEMPRE eseguire il comando `code` E scrivere il
   percorso in chat. Il comando non deve mai concludersi senza output visibile per l'utente.
4. Di' all'utente, in breve, che può modificarlo a mano (le righe seguono il formato
   `- [data ora] [MARKER] testo`) e che le modifiche valgono dal prossimo dibattito.

## Cosa NON fa

- NON lancia un dibattito (per quello c'è `/debate`).
- NON tocca `contesto.txt`, `argomento.txt`, `handoff.txt`.
- NON cancella nulla: apre e basta. È l'utente a editare nel file.

## Nota

Le stesse operazioni si possono fare anche dialogando con `/debate` (la chat-3 sa
elencare/aggiungere/togliere/modificare voci via `taccuino.py`). Questa skill è la scorciatoia
per chi preferisce mettere le mani nel file direttamente.
