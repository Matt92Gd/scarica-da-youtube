<p align="center">
  <img src="icona.png" width="96" alt="Icona di Scarica da YouTube">
</p>

<h1 align="center">Scarica da YouTube</h1>

<p align="center">
  <strong>Scarica video, playlist e canali interi da YouTube su Windows</strong><br>
  Incolla il link, premi <strong>Scarica</strong> e fa tutto da sola: strumenti già inclusi e rallentamento automatico prima dei blocchi di YouTube.
</p>

<p align="center">
  <a href="https://github.com/Matt92Gd/scarica-da-youtube/releases/latest">
    <img src="https://img.shields.io/badge/Release-v1.1.0-6366f1?style=flat-square" alt="Release v1.1.0">
  </a>
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011%2064--bit-0ea5e9?style=flat-square" alt="Windows 10/11 64 bit">
  <img src="https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square" alt="Python 3.13">
  <img src="https://img.shields.io/badge/Strumenti-Tutto%20incluso-10b981?style=flat-square" alt="yt-dlp, ffmpeg e Deno inclusi">
</p>

<p align="center">
  <a href="https://github.com/Matt92Gd/scarica-da-youtube/releases/latest"><strong>Scarica l'installer</strong></a>
  &nbsp;·&nbsp;
  <a href="#-anteprima">Anteprima</a>
  &nbsp;·&nbsp;
  <a href="#-funzioni-principali">Funzioni</a>
  &nbsp;·&nbsp;
  <a href="#-installazione-rapida">Installazione</a>
  &nbsp;·&nbsp;
  <a href="#se-qualcosa-non-va">Problemi comuni</a>
  &nbsp;·&nbsp;
  <a href="#note-e-crediti">Note</a>
</p>

---

## 📸 Anteprima

<p align="center">
  <img src="docs/screenshot-principale.png" width="100%" alt="Finestra di Scarica da YouTube durante il download di una playlist">
</p>
<p align="center">
  <sub><b>Finestra principale</b> — Qualità fino a 8K o solo audio, download paralleli, stato del limite orario e film liberi della Blender Foundation in coda.</sub>
</p>

---

## 📥 Installazione rapida

1. Apri la pagina **[Releases](https://github.com/Matt92Gd/scarica-da-youtube/releases/latest)**.
2. Scarica `ScaricaDaYouTube-Setup-….exe` e aprilo.
3. Completa l'installazione guidata: **è tutto incluso** (`yt-dlp`, `ffmpeg` e `Deno`) e non servono permessi di amministratore.

> [!NOTE]
> - **Requisiti:** Windows 10 o Windows 11 a 64 bit.
> - **Avviso di Windows:** l'installer non ha una firma digitale commerciale, quindi al primo avvio Windows SmartScreen può chiedere conferma (*Ulteriori informazioni → Esegui comunque*).

---

## ✨ Funzioni principali

### 🎬 Scaricare video e audio
- **Singoli video, playlist e canali interi:** supporta Shorts e dirette registrate; per scaricare solo una sezione di un canale aggiungi `/videos`, `/shorts` o `/streams` in fondo al link.
- **Qualità su misura:** scegli da 720p fino a 8K (preferenza SDR/AV1/H264+AAC in `.mp4`), oppure solo musica in **MP3** o **M4A**, con più video in parallelo.
- **Solo un pezzo di un video:** scarica un intervallo preciso (es. da `1:20` a `2:05`), usando la scheda video NVIDIA se disponibile o il processore, con opzione copertina dentro al file.

### 📂 Tenere tutto in ordine
- **Cartelle ordinate e numerazione:** crea una cartella dedicata per ogni playlist o canale nella destinazione scelta (anche disco di rete) e numera i file nell'ordine corretto.
- **Zero doppioni:** salta automaticamente i video e i brani audio già scaricati.
- **Playlist seguite:** salva i link che controlli spesso e scarica in un clic solo i nuovi video aggiunti.

### 🛡️ Non farsi bloccare da YouTube
- **Rallentamento preventivo:** il riquadro **Prima del limite** stima quanti video puoi ancora scaricare nell'ora e mette in pausa automaticamente prima del blocco, riprendendo da solo.
- **Pause progressive automatiche:** se YouTube applica comunque un blocco temporaneo, attende 20, 40 e poi 60 minuti mostrando l'orario di ripartenza e di fine stimata (con **Riparti ora** per forzare la ripresa a tuo rischio).

### 💡 Comodità d'uso
- **Tutto sotto controllo:** velocità, tempo rimasto, errori, notifica Windows con suono finale, aggiornamento `yt-dlp` con un clic all'avvio se esce una nuova versione.
- **Sicurezza su disco e PC:** si ferma automaticamente se scende sotto la riserva di spazio libero (5 GB) e mantiene sveglio il PC durante il download.

---

## Se qualcosa non va

| Problema | Cosa fare |
| --- | --- |
| I video non si scaricano più | Premi **Aggiorna**: YouTube cambia spesso e `yt-dlp` si adegua |
| «Limite di età: serve l'account» | Accedi a YouTube in Firefox, accendi **Account Firefox** e premi di nuovo **Scarica**. Con molti download l'account rischia limitazioni: accendilo solo quando serve |
| Alcuni video danno errore | Premi di nuovo **Scarica**: riprova solo quelli mancanti o falliti |

---

## 🔒 Dati e privacy

- **Cartella download:** i file vengono salvati in `Download\YouTube` finché non scegli un'altra destinazione con **Cambia**.
- **Elenchi e preferenze:** restano sul tuo PC in `%LOCALAPPDATA%\ScaricaDaYouTube` (o nella cartella indicata con `--portatile`) e non vengono rimossi se disinstalli l'app.
- **Account Firefox (spento di base):** la lettura dei cookie da Firefox avviene in locale tramite `yt-dlp` **solo** se accendi esplicitamente l'interruttore **Account Firefox**. Zero telemetria verso server esterni.

---

## 🔧 Sviluppo, prove e build

### Avvio da sorgente
Richiede **Python 3.13** con Pillow, oltre a `yt-dlp`, `ffmpeg` e `Deno` installati sul PC:

```powershell
pip install -r requirements.txt
python scarica_youtube.pyw
```

*(Controllo rapido sintassi del sorgente: `python -c "import ast; ast.parse(open('scarica_youtube.pyw', encoding='utf-8').read()); print('OK')"`)*

### Build dell'installer e verifica su GitHub
- L'installer completo viene compilato e verificato automaticamente su Windows da [`.github/workflows/installer.yml`](.github/workflows/installer.yml), che controlla gli **SHA-256** di `yt-dlp`, `Deno` e `ffmpeg`, crea il pacchetto con Inno Setup (`installer.iss`), installa l'app, esegue `--verifica` e la disinstalla in sicurezza.
- Per rilasciare una versione nuova: aggiorna `VERSIONE` in `scarica_youtube.pyw`, poi pubblica un'etichetta corrispondente (es. `v1.1.0`).

<details>
<summary><strong>Struttura dei file nella repository</strong></summary>

| File | Contenuto |
| --- | --- |
| `scarica_youtube.pyw` | Applicazione completa GUI Tkinter, coda, controllo limiti e `--verifica` |
| `requirements.txt` | Dipendenza Python (`Pillow`) |
| `installer.iss` | Script Inno Setup per generare `ScaricaDaYouTube-Setup-….exe` |
| `icona.png`, `icona.ico`, `fine.wav` | Risorse grafiche ed effetto sonoro di fine coda |
| `.github/workflows/installer.yml` | Workflow build, controllo SHA-256 strumenti, test installazione e Release |
| `AGENTS.md` | Istruzioni operative per chi collabora sul progetto |
| `docs/` | Schermate dell'interfaccia usate nel README |

</details>

---

## Note e crediti

Scarica solo contenuti tuoi, liberi o che hai il permesso di scaricare, nel rispetto delle leggi applicabili e delle condizioni d'uso di YouTube. L'app non è collegata, approvata o sponsorizzata da YouTube o Google.

Usa [yt-dlp](https://github.com/yt-dlp/yt-dlp), [ffmpeg](https://ffmpeg.org) (build di [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), licenza GPL v3) e [Deno](https://deno.com), ciascuno secondo la propria licenza. Nella schermata sono mostrati i film liberi della Blender Foundation.

## Licenza

Distribuito sotto licenza **GNU GPL v3** (compatibile con le build `ffmpeg` GPL v3 incluse nell'installer). Gli altri strumenti inclusi (`yt-dlp`, `Deno`) restano soggetti alle rispettive licenze open source.
