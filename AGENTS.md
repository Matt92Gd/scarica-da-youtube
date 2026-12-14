# Scarica da YouTube — Istruzioni per il progetto

Programma Windows scritto in Python 3.13 + Pillow (`scarica_youtube.pyw`) che usa `yt-dlp`, `ffmpeg` e `Deno`.

## Prima di iniziare
- Spiega sempre modifiche e risultati in italiano chiaro e semplice.
- Leggi `README.md`, poi `git status` e gli ultimi commit prima di intervenire.
- Riusa ciò che esiste già prima di aggiungere finestre, file o dipendenze.

## Modalità d'avvio
- Normale: avvio diretto da sorgente (`python scarica_youtube.pyw`) oppure tramite l'installer Windows generato dalle Releases.
- Portatile: supporta `--portatile <cartella>` per salvare elenchi, configurazioni e download accanto alla cartella specificata invece che in `%LOCALAPPDATA%\ScaricaDaYouTube`.

## Costruire e pubblicare
- L'installer completo viene compilato e verificato su Windows da `.github/workflows/installer.yml` (con controllo SHA-256 degli strumenti inclusi, installazione silenziosa, `--verifica` e disinstallazione).
- Per pubblicare una nuova versione: aggiorna `VERSIONE` in `scarica_youtube.pyw`, poi crea un'etichetta `vX.Y.Z` corrispondente.

## Vincoli da non rompere
- Le pause progressive e la stima oraria prevengono blocchi da YouTube: non toglierle e non alzare i limiti senza test approfonditi.
- L'accesso tramite cookie Firefox resta disattivato di base.
- Elenchi e preferenze dell'utente in `%LOCALAPPDATA%\ScaricaDaYouTube` (o nella cartella `--portatile`) non vanno mai cancellati automaticamente.
- In fase di test manuale, prova su 1 o 2 video brevi e liberi, mai su intere playlist reali.
