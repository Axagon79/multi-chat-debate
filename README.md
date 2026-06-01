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

## Principio invalicabile

Le sessioni nel ponte possono solo **proporre, analizzare, dibattere** — mai decidere o eseguire da sole. Ogni azione operativa (codice, commit) parte solo da **OK esplicito dell'umano**, che può intervenire in qualsiasi momento per ribaltare un accordo tra le chat.
