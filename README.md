<img src="icona.png" width="96" alt="">

# Scarica da YouTube

App per Windows che scarica video, playlist e canali interi da YouTube. Si incolla il link, si preme **Scarica** e lei fa il resto, rallentando da sola prima che YouTube blocchi la connessione.

![La finestra dell'app mentre scarica una playlist](immagini/schermata.png)

## Installazione

1. Apri la pagina **[Releases](../../releases/latest)**.
2. Scarica `ScaricaDaYouTube-Setup-….exe` e aprilo.
3. Se compare «PC protetto da Windows», premi **Ulteriori informazioni** e poi **Esegui comunque**: succede perché l'installer non ha una firma digitale a pagamento.

È tutto incluso (yt-dlp, ffmpeg e Deno) e non servono permessi di amministratore. Serve Windows 10 o 11 a 64 bit.

## Cosa fa

**Scaricare**
- Video singoli, playlist e canali interi, con Shorts e dirette registrate. Per una sola parte del canale aggiungi `/videos`, `/shorts` o `/streams` in fondo al link.
- Qualità da 720p a 8K, oppure solo musica in MP3 o M4A.
- Più video insieme.
- Solo un pezzo di un video, per esempio da 1:20 a 2:05. Usa la scheda video NVIDIA se c'è, altrimenti il processore.
- Copertina dentro il file, se la vuoi.

**Tenere in ordine**
- Una cartella per ogni playlist o canale, nella destinazione che scegli (anche un disco di rete).
- Nelle playlist i file sono numerati nell'ordine giusto.
- I video già scaricati vengono saltati.
- **Playlist seguite**: salvi i link e con un clic prendi solo i video nuovi.

**Non farsi bloccare**
- Il riquadro **Prima del limite** stima quanti video puoi ancora scaricare nell'ora (circa 450). Finiti quelli, l'app aspetta e riprende da sola.
- Se YouTube blocca lo stesso, fa pause di 20, 40 e poi 60 minuti.
- In pausa vedi a che ora riparte, a che ora dovrebbe finire e, dopo un blocco, da quando puoi scaricare di nuovo tanti video. Con **Riparti ora** salti l'attesa, a tuo rischio.

**Comodità**
- Velocità, tempo rimasto, errori e spazio libero sempre visibili.
- Si ferma prima di riempire il disco e tiene sveglio il PC finché scarica.
- Notifica di Windows e suono alla fine.
- All'avvio avvisa se c'è un yt-dlp nuovo: si aggiorna con un pulsante.

## Se qualcosa non va

| Problema | Cosa fare |
|---|---|
| I video non si scaricano più | Premi **Aggiorna**: YouTube cambia spesso e yt-dlp si adegua |
| «Limite di età: serve l'account» | Accedi a YouTube in Firefox, accendi **Account Firefox** e premi di nuovo **Scarica**. Con molti download l'account rischia limitazioni: accendilo solo quando serve |
| Alcuni video danno errore | Premi di nuovo **Scarica**: riprova solo quelli |

## Dove salva le cose

- Video: `Download\YouTube`, finché non scegli un'altra cartella con **Cambia**.
- Elenchi e preferenze: `%LOCALAPPDATA%\ScaricaDaYouTube`. Restano anche se disinstalli l'app.

## Per chi vuole il codice

Serve Python 3.13 con Pillow (`pip install -r requirements.txt`), più yt-dlp, ffmpeg e Deno installati nel PC. Poi si avvia `scarica_youtube.pyw`.

L'installer lo crea e lo prova GitHub ([installer.yml](.github/workflows/installer.yml)). Per una versione nuova: cambia `VERSIONE` in `scarica_youtube.pyw`, poi pubblica un'etichetta con lo stesso numero, per esempio `v1.0.1`.

## Note

Scarica solo contenuti tuoi, liberi o che hai il permesso di scaricare, nel rispetto delle leggi e delle condizioni di YouTube. L'app non è collegata a YouTube o Google.

Usa [yt-dlp](https://github.com/yt-dlp/yt-dlp), [ffmpeg](https://ffmpeg.org) (build di [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), licenza GPL v3) e [Deno](https://deno.com), ognuno con la propria licenza. Nella schermata ci sono i film liberi della Blender Foundation.
