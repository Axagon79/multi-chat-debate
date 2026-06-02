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

1. Trova il file `bin/sessioni.json` nel plugin (stessa cartella `bin/` dove sta lo
   script `dibattito_persistente.py`; in genere è la base directory di questa skill,
   risalendo da `skills/dibattito-reset/` alla radice del plugin e poi in `bin/`).
2. Se esiste, **cancellalo**.
3. Conferma all'utente:
   > Memoria azzerata. Il prossimo /dibattito riparte con CHAT-1 e CHAT-2 pulite,
   > che non ricordano i dibattiti precedenti.
4. Se il file **non esiste** già (nessuna memoria salvata), dillo senza errori:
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
