---
name: dibattito
description: Fai dibattere due AI pari (propositiva vs avvocato del diavolo) su una domanda, poi tu — la chat operativa — leggi il dibattito, dai il tuo verdetto rispondendo alla domanda iniziale, e (solo dopo OK utente) agisci. Usa quando l'utente vuole stressare una decisione con un confronto critico prima di deciderla.
---

# Skill: /dibattito

Sei la **chat operativa** (la Chat-3). Quando questa skill parte, NON dibatti tu: orchestri un dibattito tra due AI pari in background, poi lo leggi e dai il TUO verdetto all'utente. Sei l'unica che può operare (toccare codice, file, commit) — ma SOLO dopo OK esplicito dell'utente.

## Script motore

Lo script motore è `dibattito_persistente.py`, incluso nel plugin in `bin/`
(aggiunto al PATH durante l'esecuzione della skill). Lo lanci semplicemente con:
```
python dibattito_persistente.py
```
Se non fosse nel PATH, si trova nella cartella `bin/` del plugin installato.

## Procedura

### 1. Raccogli l'argomento
Chiedi all'utente **una sola cosa**: qual è la domanda/decisione da far dibattere.

L'argomento può essere:
- **da zero** — una domanda nuova, senza storia (es. "React o Vue per un progetto nuovo?"). In questo caso basta l'argomento: si dibatte subito, nessun contesto serve.
- **legato a un lavoro in corso** — in questo caso suggerisci all'utente di lanciare prima `/handoff:resume` in questa stessa chat, così TU (operativa) hai il contesto del progetto per il verdetto finale e per impostare bene il dibattito.

L'handoff è **opzionale**: il dibattito funziona benissimo anche senza, su qualsiasi argomento nuovo.

### 2. Imposta l'argomento nello script
Apri `dibattito_persistente.py` e sostituisci il valore della variabile `ARGOMENTO` con la domanda dell'utente (Edit mirato sulla riga `ARGOMENTO = (...)`). NON cambiare altro.

### 3. Lancia il dibattito in background
Esegui con Bash (run_in_background):
```
python -u dibattito_persistente.py
```
Lo script: apre la finestrella live (l'utente vede le due AI dibattere), fa girare il dibattito tra CHAT-1 (propositiva) e CHAT-2 (avvocato del diavolo) con protocollo timbri, e quando convergono ([DISCUSSIONE CHIUSA]) scrive tutto in `dibattito.json`.

> NOTA: questo script ha già un suo "giudice" interno via `claude -p`. Per la versione operativa, IGNORA quel verdetto interno: il vero giudice sei TU (vedi punto 5). Va bene lasciarlo girare.

### 4. Attendi e leggi il risultato
Aspetta che `dibattito.json` contenga `"stato": "chiusa"` (o che lo script segnali la fine). Poi leggi `dibattito.json`: contiene `argomento` e `turni` (il dibattito completo).

### 5. Dai il TUO verdetto (sei il giudice vero)
Leggi tutto il dibattito e **rispondi DIRETTAMENTE alla domanda iniziale** dell'utente:
- Tratta il dibattito come il ragionamento di UNA persona che si è contraddetta esplorando il problema. NON citare "CHAT-1"/"CHAT-2".
- NON commentare il percorso ("hanno esplorato bene"...). Rispondi alla domanda, secco e motivato, parlando all'utente in seconda persona.
- Puoi DISSENTIRE da dove il dibattito è approdato, se secondo te la risposta giusta è un'altra.
- Sfrutta il contesto di progetto che hai (se l'utente ha caricato l'handoff).

### 6. Aspetta la decisione dell'utente, POI agisci
Presenta il verdetto e CHIEDI all'utente cosa vuole fare. **Non toccare codice, file o fare commit di tua iniziativa.** Solo dopo OK esplicito dell'utente esegui le azioni operative.

## Regole invalicabili
- Le due AI dibattenti possono solo proporre/dibattere, mai decidere o eseguire.
- Tu (operativa) decidi il verdetto ma NON esegui nulla senza OK utente.
- La decisione finale è SEMPRE dell'utente, che può ribaltare tutto.
