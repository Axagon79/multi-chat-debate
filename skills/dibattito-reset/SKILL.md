---
name: dibattito-reset
description: Azzera la memoria delle due AI del dibattito (CHAT-1 e CHAT-2). Dopo il reset, il prossimo /dibattito riparte con chat pulite che non ricordano i dibattiti precedenti. Usa quando vuoi cambiare completamente argomento senza che le vecchie discussioni influenzino le nuove.
---

# Skill: /dibattito-reset

Azzera la **memoria persistente** dei due dibattenti del plugin `multi-chat-debate`.

## Contesto

Normalmente CHAT-1 e CHAT-2 **ricordano** i dibattiti precedenti: i loro
`session_id` sono salvati in `bin/sessioni.json` e ripresi (`claude --resume`) a
ogni nuovo dibattito. Questo è voluto — la memoria continua è il cuore del progetto.

A volte però vuoi **ricominciare da zero**: cambiare del tutto argomento senza che le
vecchie discussioni influenzino le nuove. Questa skill serve a quello.

## Cosa fa

La memoria è **legata alla chat con cui parli** (la chat-3): ogni chat-3 ha il suo file
`bin/sessioni-<id>.json`, dove `<id>` è il valore di `CLAUDE_CODE_SESSION_ID`. Il reset
azzera la memoria **di questa chat-3**, non quella di altre conversazioni. Dentro quel file
c'è anche la **cartella del progetto** scelta (cwd delle chat): cancellandolo, al prossimo
/dibattito verrà richiesta di nuovo. Tutto coerente.

1. Trova nella cartella `bin/` del plugin (dove sta `dibattito_persistente.py`) il file
   `sessioni-<id>.json` che corrisponde a `CLAUDE_CODE_SESSION_ID` di questa chat. In dubbio,
   leggi quella variabile d'ambiente per sapere quale file ti riguarda.
2. Se esiste, **cancellalo**. (Non toccare i `sessioni-*.json` di altre chat-3.)
3. Conferma all'utente:
   > Memoria azzerata per questa chat. Il prossimo /dibattito riparte con CHAT-1 e CHAT-2
   > pulite, che non ricordano i dibattiti precedenti di questa conversazione.
4. Se il file **non esiste** già (nessuna memoria salvata in questa chat), dillo senza errori:
   > Nessuna memoria da azzerare: le chat sono già pulite.

## Cosa NON fa

- NON lancia un dibattito (per quello c'è `/dibattito`).
- NON tocca `handoff.txt` né `argomento.txt` (sono contesto della singola sessione,
  non memoria delle chat).
- NON cancella nulla fuori dalla cartella `bin/` del plugin.

## Nota

Il reset agisce sul "foglietto" coi numeri di sessione: dopo, lo script non sa più
quali conversazioni riprendere, quindi alla prossima esecuzione CHAT-1 e CHAT-2
nascono nuove. Le vecchie sessioni restano dentro Claude ma non vengono più richiamate.
