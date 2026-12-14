"""Scarica da YouTube: finestra semplice che usa yt-dlp."""
import base64
import collections
import ctypes
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
import winreg
import winsound
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, ttk
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont, ImageTk

VERSIONE = "1.1.0"
QUI = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
RISORSE = getattr(sys, "_MEIPASS", QUI)  # icona e suono
STRUMENTI = os.path.join(QUI, "strumenti")  # yt-dlp, ffmpeg e Deno messi dall'installer


def cerca(nome):
    """Il programma incluso nell'installer, altrimenti quello già presente nel PC."""
    for p in (os.path.join(STRUMENTI, nome), shutil.which(nome), os.path.expandvars("%LOCALAPPDATA%\\Microsoft\\WinGet\\Links\\" + nome),
              "C:\\ffmpeg\\bin\\" + nome):
        if p and os.path.exists(p):
            return p
    return nome


def cartella_download():
    """La cartella Download di Windows, anche se è stata spostata."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Downloads")


YT = cerca("yt-dlp.exe")
FFMPEG = os.path.dirname(cerca("ffmpeg.exe"))
DENO = os.path.join(STRUMENTI, "deno.exe")
portatile = next((sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == "--portatile"), None)
if portatile:
    DATI = os.path.abspath(portatile)
    ELENCHI = os.path.dirname(DATI)
    PARTENZA = ELENCHI
    os.makedirs(DATI, exist_ok=True)
elif os.path.basename(QUI) == "App" and os.path.exists(os.path.join(QUI, "..", "gia-scaricati.txt")):
    # versione portatile: programma in «App», elenchi e download nella cartella che la contiene
    DATI, ELENCHI = QUI, os.path.dirname(QUI)
    PARTENZA = ELENCHI
else:
    DATI = ELENCHI = os.path.expandvars(r"%LOCALAPPDATA%\ScaricaDaYouTube")
    PARTENZA = os.path.join(cartella_download(), "YouTube")
    os.makedirs(DATI, exist_ok=True)
USCITA = PARTENZA  # dove finiscono i download: si sceglie dalla finestra
ARCHIVIO = os.path.join(ELENCHI, "gia-scaricati.txt")
ARCHIVIO_AUDIO = os.path.join(ELENCHI, "gia-scaricati-audio.txt")
SEGUITE = os.path.join(DATI, "playlist_seguite.json")
PREFERENZE = os.path.join(DATI, "preferenze.json")
NASCOSTO = subprocess.CREATE_NO_WINDOW
ATTESE_LIMITE = (20 * 60, 40 * 60, 60 * 60)  # pause se YouTube mette un limite: più lunghe se il blocco continua
SUONO = os.path.join(RISORSE, "fine.wav")  # si può sostituire con un altro .wav
RISERVA_GB = 5  # sotto questo spazio libero ci si ferma
APP_ID = "ScaricaDaYouTube.App"
ICONA = os.path.join(RISORSE, "icona")  # .ico per Windows, .png per la finestra


def alta(res):
    return ["-f", "bv*+ba/b", "-S", f"res{res},hdr:sdr,vcodec:av01,acodec:aac", "--merge-output-format", "mp4"]


QUALITA = {
    "Massima (fino a 8K)": alta(""),
    "4K (2160p)": alta(":2160"),
    "2K (1440p)": alta(":1440"),
    "1080p (consigliata)": ["-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264,acodec:aac", "--merge-output-format", "mp4"],
    "720p (più leggera)": ["-f", "bv*+ba/b", "-S", "res:720,vcodec:h264,acodec:aac", "--merge-output-format", "mp4"],
    "Solo audio (M4A)": ["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a"],
    "Solo audio (MP3)": ["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "mp3", "--audio-quality", "0"],
}
# GB per ora di video, stima prudente per l'avviso sullo spazio
GB_ORA = {"Massima (fino a 8K)": 24, "4K (2160p)": 12, "2K (1440p)": 6, "1080p (consigliata)": 1.3, "720p (più leggera)": 0.8}
ACCOUNT = ["--cookies-from-browser", "firefox"]  # legge l'accesso da Firefox solo se la casella è accesa
# YouTube accetta circa 1000 richieste l'ora da chi non ha fatto l'accesso (wiki di yt-dlp).
RICHIESTE_ORA = 900
PEZZO_GB = 5  # «Solo un pezzo»: oltre questo peso non si scarica tutto il video
RITMO = os.path.join(DATI, "ritmo.json")
MODI = [  # (richieste per video, opzioni): prima la leggera, l'altra solo se la prima fallisce
    # «dashy» divide ogni file in pezzi da 10 MB: 4 alla volta, senza richieste in più che contano per il limite
    (2, ["--extractor-args", "youtube:player_client=visionos;skip=hls;formats=dashy", "-N", "4"]),
    (6, []),
]
INUTILE = re.compile(r"limite di età|aperto in un altro|private video|has been removed|account.*terminated|not available in your country|copyright", re.I)
ETA = re.compile(r"confirm your age|inappropriate for some users", re.I)
LIMITE = re.compile(r"rate-limited|not a bot|HTTP Error 429|try again later", re.I)
BASE = [YT, "--ignore-config", "--encoding", "utf-8", "--color", "never"] + (["--js-runtimes", "deno:" + DENO] if os.path.exists(DENO) else [])


def nome_cartella(testo):
    """Stessa pulizia dei nomi che fa yt-dlp su Windows."""
    for a, b in zip('<>:"/\\|?*', "＜＞：＂⧸⧹｜？＊"):
        testo = testo.replace(a, b)
    return testo.strip().rstrip(".") or "Senza nome"


def gb_liberi(*dove):
    """Spazio libero; senza indicazioni, il minore tra il disco di lavoro e quello di destinazione."""
    liberi = []
    for d in dove or (DATI, USCITA):
        try:
            liberi.append(shutil.disk_usage(d).free / 1024 ** 3)
        except OSError:
            if dove:
                raise
    return min(liberi, default=0)


def leggi_uscita():
    try:
        with open(PREFERENZE, encoding="utf-8") as f:
            return json.load(f).get("cartella") or PARTENZA
    except (OSError, ValueError, AttributeError):
        return PARTENZA


def salva_uscita(cartella):
    with open(PREFERENZE + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"cartella": cartella}, f, ensure_ascii=False)
    os.replace(PREFERENZE + ".tmp", PREFERENZE)


def prova_scrittura(cartella):
    """Lancia OSError se lì non si può scrivere."""
    prova = os.path.join(cartella, f"~prova{os.getpid()}.tmp")
    with open(prova, "w"):
        pass
    os.remove(prova)


def secondi(testo):
    """«1:23», «1:02:03» o «83» in secondi; None se non è un tempo."""
    if not re.fullmatch(r"\d+(:[0-5]?\d){0,2}", testo.strip()):
        return None
    n = 0
    for parte in testo.strip().split(":"):
        n = n * 60 + int(parte)
    return n


def orario(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def ore(t):
    return time.strftime("%H:%M", time.localtime(t))


def durata(minuti):
    return f"{int(minuti // 60)} h {int(minuti % 60)} min" if minuti >= 60 else f"{int(minuti) + 1} min"


def avvisa(titolo, testo, suono=None):
    """Notifica di Windows. Se non riesce, pazienza: il risultato è comunque nella finestra.

    Con «suono» (un .wav) la notifica resta muta e si sente quello."""
    if suono:
        try:
            winsound.PlaySound(suono, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except RuntimeError:
            suono = None  # file mancante: si torna al suono normale
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\AppUserModelId\\" + APP_ID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Scarica da YouTube")
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, ICONA + ".png")
        xml = f"<toast><visual><binding template='ToastGeneric'><text>{escape(titolo)}</text><text>{escape(testo)}</text></binding></visual>" + ("<audio silent='true'/>" if suono else "") + "</toast>"
        xml = xml.replace('"', "&quot;")
        ps = ("[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
              "[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime];"
              f'$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml("{xml}");'
              f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_ID}').Show("
              "(New-Object Windows.UI.Notifications.ToastNotification $x))")
        subprocess.Popen(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(ps.encode("utf-16-le")).decode()],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=NASCOSTO)
    except OSError:
        pass


def versione_num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def versioni():
    """(versione di yt-dlp installata, ultima disponibile); testi vuoti se non si riesce a sapere."""
    def chiedi(cmd):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                               timeout=60, creationflags=NASCOSTO)
            return max(re.findall(r"^\s*(\d{4}\.\d\d\.\d\d(?:\.\d+)?)\s*$", p.stdout, re.M), default="")
        except (OSError, subprocess.TimeoutExpired):
            return ""
    if YT.startswith(STRUMENTI):
        try:
            with urllib.request.urlopen("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", timeout=20) as risposta:
                return chiedi([YT, "--version"]), json.load(risposta)["tag_name"]
        except (OSError, ValueError, KeyError):
            return chiedi([YT, "--version"]), ""
    return chiedi([YT, "--version"]), chiedi(["winget", "show", "--id", "yt-dlp.yt-dlp", "-e", "--versions", "--source", "winget",
                                              "--accept-source-agreements", "--disable-interactivity"])


def resta_sveglio(si):
    """Impedisce la sospensione del PC (lo schermo può spegnersi). Vale per il filo che la chiama: va usata
    sempre dalla finestra. Se l'app si chiude, Windows torna normale da solo."""
    ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(0x80000000 | (1 if si else 0)))


def solo_audio(qualita):
    return qualita.startswith("Solo audio")


def archivio(qualita):
    return ARCHIVIO_AUDIO if solo_audio(qualita) else ARCHIVIO


def leggi_archivio(qualita):
    try:
        with open(archivio(qualita), encoding="utf-8") as f:
            return {r.split()[1] for r in f if len(r.split()) == 2}
    except OSError:
        return set()


def cartella_di(nome, qualita):
    return os.path.join(USCITA, nome_cartella(nome + (" (audio)" if solo_audio(qualita) else "")))


def trova_file(v, nomi=None):
    """Il file già scaricato di un video, oppure None. Il numero davanti può essere cambiato."""
    if v.get("file") and os.path.exists(v["file"]):
        return v["file"]
    titolo = nome_cartella(v["titolo"]).casefold()
    if nomi is None:
        nomi = elenca(v["cartella"])
    for n in nomi:
        base, est = os.path.splitext(n)
        if est.lower() in (".mp4", ".mkv", ".webm", ".m4a", ".mp3") and re.sub(r"^\d{3} - ", "", base).casefold() == titolo:
            return os.path.join(v["cartella"], n)
    return None


def elenca(cartella):
    try:
        return os.listdir(cartella)
    except OSError:
        return []


def leggi_seguite():
    try:
        with open(SEGUITE, encoding="utf-8") as f:
            return [d for d in json.load(f) if d.get("url")]
    except (OSError, ValueError, AttributeError):
        return []


def salva_seguite(dati):
    with open(SEGUITE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False, indent=1)
    os.replace(SEGUITE + ".tmp", SEGUITE)


class Ritmo:
    """Conta le richieste dell'ultima ora, anche tra un avvio e l'altro."""

    def __init__(self):
        self.lock = threading.Lock()
        try:
            with open(RITMO, encoding="utf-8") as f:
                self.dati = [(float(t), int(n)) for t, n in json.load(f)]
        except (OSError, ValueError, TypeError):
            self.dati = []

    def attesa_per(self, n):
        """(richieste ancora libere, secondi prima di poterne fare altre n)."""
        with self.lock:
            ora = time.time()
            dati = [d for d in self.dati if ora - 3600 < d[0] <= ora]
        libere = max(0, RICHIESTE_ORA - sum(d[1] for d in dati))
        if n <= libere:
            return libere, 0
        giri, troppe = divmod(n - libere, RICHIESTE_ORA)
        for t, k in dati:
            troppe -= k
            if troppe <= 0:
                return libere, t + 3600 - ora + giri * 3600
        return libere, (giri + 1) * 3600

    def prenota(self, n, comunque=False):
        """0 se si può partire subito, altrimenti i secondi da aspettare. «comunque»: segna e basta."""
        with self.lock:
            ora = time.time()
            self.dati = [d for d in self.dati if ora - 3600 < d[0] <= ora]
            troppe = sum(d[1] for d in self.dati) + n - RICHIESTE_ORA
            if troppe > 0 and not comunque:
                for t, k in self.dati:
                    troppe -= k
                    if troppe <= 0:
                        return t + 3600 - ora + 1
            self.dati.append((ora, n))
            try:
                with open(RITMO + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(self.dati, f)
                os.replace(RITMO + ".tmp", RITMO)
            except OSError:
                pass
            return 0


    def piano(self, video, costo, da=0):
        """(quando potrà partire ognuno dei prossimi «video», quando il conteggio torna a zero)."""
        ora = time.time()
        with self.lock:
            dati = collections.deque(d for d in self.dati if ora - 3600 < d[0] <= ora)
        vuoto = dati[-1][0] + 3600 if dati else ora
        usate, t, partenze = sum(d[1] for d in dati), max(ora, da), []
        for _ in range(video):
            while dati and (dati[0][0] <= t - 3600 or usate + costo > RICHIESTE_ORA):
                prima, k = dati.popleft()
                usate -= k
                t = max(t, prima + 3600)
            partenze.append(t)
            dati.append((t, costo))
            usate += costo
            t += 3  # secondi per video, misurati scaricando le sigle 3 alla volta
        return partenze, vuoto


class Motore:
    """Legge la lista e scarica. Parla con la finestra solo tramite self.eventi."""

    def __init__(self, qualita="1080p (consigliata)", insieme=3, account=False, copertina=False, pezzo=None):
        self.qualita, self.insieme, self.account, self.copertina = qualita, insieme, account, copertina
        self.pezzo = pezzo  # (da, a) in secondi
        self.velocita = {}
        self.pieno = False
        self.coda = queue.Queue()
        self.eventi = queue.Queue()
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.processi = set()
        self.pausa_fino = 0
        self.eta = set()  # video con limite di età
        self.blocchi = 0  # blocchi di YouTube di fila
        self.persa = ""  # errore di scrittura nella cartella scelta
        self.ritmo_fino = 0
        self.forzato = False  # «Riparti ora»: niente freno fino alla fine o al prossimo blocco di YouTube
        self.ritmo = Ritmo()

    @property
    def costo(self):
        return MODI[0][0] + (6 if self.account else 0)  # richieste per video

    def forza(self):
        with self.lock:
            self.forzato = True
            self.ritmo_fino = 0
            self.pausa_fino = min(self.pausa_fino, time.time())

    def _avvia(self, cmd, **kw):
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                             encoding="utf-8", errors="replace", creationflags=NASCOSTO, **kw)
        with self.lock:
            self.processi.add(p)
        if self.stop.is_set():
            self._chiudi(p)
        return p

    @staticmethod
    def _chiudi(p):
        if p.poll() is None:  # /T: yt-dlp lavora in un processo figlio
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NASCOSTO)

    def ferma(self):
        self.stop.set()
        with self.lock:
            attivi = list(self.processi)
        for p in attivi:
            self._chiudi(p)

    def leggi_lista(self, url):
        p = self._avvia(BASE + ["--compat-options", "no-youtube-unavailable-videos", "--flat-playlist", "-J"]
                        + (ACCOUNT if self.account else []) + ["--", url],
                        stderr=subprocess.PIPE)
        out, err = p.communicate()
        with self.lock:
            self.processi.discard(p)
        if self.stop.is_set():
            return None
        if p.returncode or not out.strip():
            if ETA.search(err):
                raise RuntimeError("Il video ha un limite di età e " + ("l'account aperto in Firefox non basta: controlla di aver fatto l'accesso a YouTube e che l'account sia di un adulto."
                                   if self.account else "YouTube lo dà solo a chi ha fatto l'accesso.\nAccendi «Account Firefox» e premi Scarica."))
            riga = (err.strip().splitlines() or ["Link non leggibile"])[-1]
            raise RuntimeError(re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*\S+:\s*)?", "", riga))
        d = json.loads(out)
        if d.get("_type") != "playlist":
            return "Video singoli", [dict(id=d["id"], titolo=d.get("title") or d["id"], url=d["webpage_url"], pre="", durata=d.get("duration") or 0)], 0
        video, visti, saltati = [], set(), 0
        canale = "list=" not in (d.get("webpage_url") or url)

        def voci(d):  # un canale intero è fatto di più liste: video, dirette, Shorts
            for e in d.get("entries") or []:
                if e and e.get("entries") is not None:
                    yield from voci(e)
                else:
                    yield e

        for i, e in enumerate(voci(d), 1):
            # senza durata sono privati, rimossi o dirette non finite; agli Shorts invece YouTube non la mette mai
            if not e or not (e.get("duration") or "/shorts/" in (e.get("url") or "")):
                saltati += 1
                continue
            if e["id"] in visti:
                continue
            visti.add(e["id"])
            video.append(dict(id=e["id"], titolo=e.get("title") or e["id"], url=e["url"],
                              pre="" if canale else f"{i:03d} - ", durata=e.get("duration") or 0))
        return d.get("title") or "Playlist", video, saltati

    def scarica(self, video):
        for v in video:
            self.coda.put(v)
        ts = [threading.Thread(target=self._lavora, daemon=True) for _ in range(self.insieme)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    def _lavora(self):
        while not self.stop.is_set():
            if time.time() < self.pausa_fino:
                time.sleep(0.5)
                continue
            if self.persa:
                return
            if gb_liberi() < RISERVA_GB:
                self.pieno = True
                return
            try:
                v = self.coda.get_nowait()
            except queue.Empty:
                return
            while not self.stop.is_set():
                if time.time() < self.pausa_fino:  # YouTube ha bloccato mentre si aspettava il turno
                    self.stop.wait(0.5)
                    continue
                attesa = self.ritmo.prenota(MODI[0][0], comunque=self.forzato)
                if not attesa:
                    break
                with self.lock:
                    if not self.forzato:
                        self.ritmo_fino = time.time() + attesa
                self.stop.wait(min(attesa, 1))
            if self.stop.is_set():
                return
            partito = time.time()
            esito, testo = self._uno(v)
            with self.lock:  # chi era partito prima dell'ultima pausa non conta: è lo stesso blocco
                if partito >= self.pausa_fino:
                    if esito == "limite":
                        self.pausa_fino = time.time() + ATTESE_LIMITE[min(self.blocchi, len(ATTESE_LIMITE) - 1)]
                        self.blocchi += 1
                        self.forzato = False
                    elif esito == "fatto":
                        self.blocchi = 0
            if esito == "limite":
                self.coda.put(v)
                self.eventi.put(("stato", v["id"], "attesa", "In attesa (limite YouTube)"))
            else:
                self.eventi.put(("stato", v["id"], esito, testo))

    def _uno(self, v):
        # la modalità leggera non usa l'account, quindi con l'account si va solo in quella normale
        modi = [(6, ACCOUNT)] if self.account else MODI
        for i, (richieste, opzioni) in enumerate(modi):
            if i or self.account:
                self.ritmo.prenota(richieste, comunque=True)
            try:
                esito, testo = self._prova(v, opzioni)
            except OSError as e:
                return "errore", f"Errore: {e}"
            if esito != "errore" or INUTILE.search(testo):
                break
        return esito, testo

    def _prova(self, v, opzioni):
        # Ogni video si scarica in una cartella sua, svuotata prima e dopo: riprendere un file a pezzi
        # interrotto a metà lo rovinerebbe, quindi si riparte sempre da zero.
        temp = os.path.join(DATI, "temp", re.sub(r"[^\w-]", "_", v["id"]))
        shutil.rmtree(temp, ignore_errors=True)
        try:
            return self._esegui(v, opzioni, temp)
        finally:
            shutil.rmtree(temp, ignore_errors=True)

    def _consegna(self, v, pronto, nome):
        """Porta il file finito nella cartella scelta. Il nome vero arriva solo a copia completa."""
        if not v.get("forza") and os.path.exists(os.path.join(v["cartella"], nome)):
            base, est = os.path.splitext(nome)  # un altro video con lo stesso titolo: non va sovrascritto
            nome = f"{base} [{v['id']}]{est}"
        finale, provvisorio = os.path.join(v["cartella"], nome), os.path.join(v["cartella"], f"~{v['id']}.copia")
        try:
            os.makedirs(v["cartella"], exist_ok=True)
            try:
                os.replace(pronto, finale)  # stesso disco: immediato
            except OSError:
                totale, fatto, ultimo = os.path.getsize(pronto) or 1, 0, 0
                with open(pronto, "rb") as da, open(provvisorio, "wb") as a:
                    while blocco := da.read(4 * 1024 ** 2):
                        if self.stop.is_set():
                            break
                        a.write(blocco)
                        fatto += len(blocco)
                        if time.time() - ultimo > 0.25:
                            ultimo = time.time()
                            self.eventi.put(("stato", v["id"], "lavoro", f"Copio  {fatto / totale * 100:.0f}%"))
                if self.stop.is_set():
                    os.remove(provvisorio)
                    return "attesa", "Fermato"
                os.replace(provvisorio, finale)
        except OSError as e:
            try:
                os.remove(provvisorio)
            except OSError:
                pass
            if isinstance(e, PermissionError) and os.path.exists(finale):
                return "errore", "Errore: il file è aperto in un altro programma"
            self.persa = e.strerror or str(e)
            raise
        v["file"] = finale
        if not v.get("forza"):
            with self.lock, open(archivio(self.qualita), "a", encoding="utf-8") as f:
                f.write(f"youtube {v['id']}\n")
        return "fatto", "Scaricato"

    def _taglia(self, v, temp):
        """Ritaglia il pezzo dal video intero appena scaricato: con la scheda video NVIDIA se si può, se no col processore."""
        self.eventi.put(("stato", v["id"], "lavoro", "Taglio il pezzo…"))
        intero, (da, a) = v["file"], self.pezzo
        pronto = os.path.join(temp, "pezzo" + os.path.splitext(intero)[1])
        entra = ["-ss", str(da), "-to", str(a), "-i", intero]
        esce = ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", pronto]
        nvidia = ["-hwaccel", "cuda", "-hwaccel_output_format", "cuda"] + entra + ["-vf", "scale_cuda=format=yuv420p"]
        qualita = ["-preset", "p3", "-rc", "vbr", "-cq", "26", "-b:v", "0"]
        if solo_audio(self.qualita):
            modi = [entra + ["-map", "0", "-c", "copy", pronto], entra + ["-map", "0:a", "-c", "copy", pronto]]
        else:
            modi = [nvidia + ["-c:v", "h264_nvenc"] + qualita + esce,
                    nvidia + ["-c:v", "hevc_nvenc", "-tag:v", "hvc1"] + qualita + esce,  # 8K: troppo grande per l'H.264 della scheda
                    entra + ["-c:v", "libx264", "-preset", "fast", "-crf", "20"] + esce]
        for modo in modi:
            p = self._avvia([os.path.join(FFMPEG, "ffmpeg.exe"), "-y", "-v", "error"] + modo, stderr=subprocess.DEVNULL)
            p.communicate()
            with self.lock:
                self.processi.discard(p)
            if self.stop.is_set():
                return "attesa", "Fermato"
            if p.returncode == 0:
                return self._consegna(v, pronto, os.path.basename(intero))
        return "errore", "Errore: non riesco a tagliare il pezzo"

    def _esegui(self, v, opzioni, temp):
        self.eventi.put(("stato", v["id"], "lavoro", "Preparo…"))
        pezzo, taglia = "", False
        if self.pezzo:
            da, a = self.pezzo
            pezzo = f" ({orario(da)}-{orario(a)})".replace(":", ".")
            peso = v["durata"] / 3600 * GB_ORA.get(self.qualita, 0.15)
            # Prendere tutto il video e tagliarlo qui è più veloce che farsi dare solo il pezzo da YouTube,
            # tranne con i video enormi o di durata sconosciuta (dirette).
            taglia = 0 < peso < min(PEZZO_GB, gb_liberi() - RISERVA_GB)
            if not taglia:
                opzioni = [x.replace(";formats=dashy", "") for x in opzioni] + ["--download-sections", f"*{da}-{a}", "--force-keyframes-at-cuts"]
                self.eventi.put(("stato", v["id"], "lavoro", "Scarico il pezzo…"))
        cmd = BASE + ["--windows-filenames", "--no-playlist", "--ffmpeg-location", FFMPEG, "--newline",
                      "--embed-metadata", "--no-quiet", "--progress", "--print", "after_move:@F|%(filepath)s",
                      "--progress-template", "download:@P|%(info.vcodec)s|%(progress._percent_str)s|%(progress.speed)s",
                      "-P", "home:" + os.path.join(temp, "intero"), "-P", "temp:" + temp,
                      "-o", v["pre"] + "%(title)s" + pezzo + ".%(ext)s"]
        if self.copertina or solo_audio(self.qualita):
            cmd += ["--embed-thumbnail", "--convert-thumbnails", "jpg"]
        p = self._avvia(cmd + opzioni + QUALITA[self.qualita] + ["--", v["url"]], stderr=subprocess.STDOUT)
        errore, ultimo, v["file"] = "", 0, None
        for riga in p.stdout:
            riga = riga.strip()
            if riga.startswith("@P|"):
                if time.time() - ultimo > 0.25:
                    ultimo = time.time()
                    _, codec, perc, vel = (riga.split("|") + ["", ""])[:4]
                    cosa = "Audio" if codec == "none" else "Video"
                    try:
                        fatto, v_ora = float(perc.strip().rstrip("%")), float(vel)
                    except ValueError:
                        continue
                    self.velocita[v["id"]] = v_ora
                    self.eventi.put(("stato", v["id"], "lavoro", f"{cosa}  {fatto:.0f}%"))
            elif riga.startswith("@F|"):
                v["file"] = riga[3:]
            elif riga.startswith("[ExtractAudio]"):
                self.eventi.put(("stato", v["id"], "lavoro", "Converto l'audio…"))
            elif riga.startswith("[Merger]"):
                self.eventi.put(("stato", v["id"], "lavoro", "Unisco audio e video…"))
            elif riga.startswith("ERROR"):
                errore = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*\S+:\s*)?", "", riga)
        p.wait()
        self.velocita.pop(v["id"], None)
        with self.lock:
            self.processi.discard(p)
        if self.stop.is_set():
            return "attesa", "Fermato"
        if p.returncode == 0 and taglia:
            return self._taglia(v, temp)
        if p.returncode == 0 and v.get("file"):
            return self._consegna(v, v["file"], os.path.basename(v["file"]))
        if ETA.search(errore):
            self.eta.add(v["id"])
            return "errore", "Limite di età: " + ("l'account non basta" if self.account else "serve l'account")
        if LIMITE.search(errore):
            return "limite", errore
        return "errore", "Errore: " + (errore or "sconosciuto")[:120]


SFONDO, PANNELLO, CAMPO, BORDO = "#0b0d14", "#141823", "#1e2331", "#2c3448"
TESTO, TENUE, SPENTO = "#eef0f6", "#98a2ba", "#5d667d"
ROSSO1, ROSSO2, AZZURRO = "#f0384f", "#cf1a3c", "#3d8bff"
VERDE, ROSSO, BLU, GIALLO = "#4ade80", "#f87171", "#7db4ff", "#fbbf24"
FONT, FORTE = "Segoe UI", "Segoe UI Semibold"
ICONE = {"scarica": 0xE896, "ferma": 0xE71A, "incolla": 0xE77F, "cartella": 0xE8B7, "aggiorna": 0xE72C, "lista": 0xE8FD,
         "fatti": 0xE73E, "limite": 0xEA18, "errori": 0xE7BA, "vel": 0xEC4A, "tempo": 0xE916, "spazio": 0xEDA2,
         "piu": 0xE710, "togli": 0xE74D, "info": 0xE946, "domanda": 0xE9CE}


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def forma(w, h, raggio, sopra, sotto=None, bordo=None, spesso=1):
    """Rettangolo arrotondato, liscio, con sfumatura verticale e bordo facoltativi."""
    z = 4
    maschera = Image.new("L", (w * z, h * z), 0)
    ImageDraw.Draw(maschera).rounded_rectangle((0, 0, w * z - 1, h * z - 1), raggio * z, fill=255)
    a, b = rgb(sopra), rgb(sotto or sopra)
    striscia = Image.new("RGB", (1, h))
    for y in range(h):
        k = y / max(1, h - 1)
        striscia.putpixel((0, y), tuple(round(m + (n - m) * k) for m, n in zip(a, b)))
    im = striscia.resize((w * z, h * z))
    if bordo:
        dentro = Image.new("L", (w * z, h * z), 0)
        g = spesso * z
        ImageDraw.Draw(dentro).rounded_rectangle((g, g, w * z - 1 - g, h * z - 1 - g), raggio * z - g, fill=255)
        im = Image.composite(im, Image.new("RGB", im.size, rgb(bordo)), dentro)
    im = im.convert("RGBA")
    im.putalpha(maschera)
    return im.resize((w, h), Image.LANCZOS)


class Avvisi:
    """Finestrelle di messaggio nello stesso stile dell'app."""

    app = None

    @classmethod
    def _apri(cls, titolo, testo, icona, colore, pulsanti, parent=None):
        app, sopra = cls.app, parent or cls.app
        s, esito = app.s, []
        f = tk.Toplevel(sopra, bg=SFONDO)
        f.withdraw()
        f.title(titolo)
        f.transient(sopra)
        f.resizable(False, False)
        c = ttk.Frame(f, style="Card.TFrame", padding=int(22 * s))
        c.pack(padx=int(14 * s), pady=int(14 * s))
        ttk.Label(c, image=app.icona(icona, colore, 26), style="Card.TLabel").grid(row=0, column=0, sticky="n", padx=(0, int(16 * s)))
        d = ttk.Frame(c, style="Dentro.TFrame")
        d.grid(row=0, column=1, sticky="w")
        ttk.Label(d, text=titolo, style="Card.TLabel", font=(FORTE, 13)).pack(anchor="w")
        ttk.Label(d, text=testo, style="CardTenue.TLabel", wraplength=int(420 * s), justify="left").pack(anchor="w", pady=(6, 0))
        b = ttk.Frame(c, style="Dentro.TFrame")
        b.grid(row=1, column=0, columnspan=2, sticky="e", pady=(int(20 * s), 0))

        def chiudi(v):
            esito.append(v)
            f.destroy()

        for nome, valore, stile in pulsanti:
            w = ttk.Button(b, text=nome, style=stile, command=lambda v=valore: chiudi(v))
            w.pack(side="left", padx=(int(8 * s), 0))
        f.bind("<Return>", lambda e: chiudi(pulsanti[-1][1]))
        f.bind("<Escape>", lambda e: chiudi(pulsanti[0][1]))
        f.update_idletasks()
        f.geometry(f"+{sopra.winfo_rootx() + (sopra.winfo_width() - f.winfo_reqwidth()) // 2}"
                   f"+{sopra.winfo_rooty() + max(20, (sopra.winfo_height() - f.winfo_reqheight()) // 3)}")
        f.deiconify()
        app.scura(f)
        f.grab_set()
        w.focus_set()
        sopra.wait_window(f)
        return esito[0] if esito else pulsanti[0][1]

    @classmethod
    def showinfo(cls, titolo, testo, parent=None):
        cls._apri(titolo, testo, "info", AZZURRO, [("Ho capito", True, "Accento.TButton")], parent)

    @classmethod
    def showerror(cls, titolo, testo, parent=None):
        cls._apri(titolo, testo, "errori", ROSSO, [("Chiudi", True, "Accento.TButton")], parent)

    @classmethod
    def askyesno(cls, titolo, testo, parent=None):
        return cls._apri(titolo, testo, "domanda", GIALLO, [("Annulla", False, "Card.TButton"), ("Sì, chiudi", True, "Accento.TButton")], parent)


messagebox = Avvisi


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scarica da YouTube")
        self.motore = None
        self.stati = {}
        self.video = {}
        self.gia_prima = 0
        self.inizio = 0
        self.saltati = 0
        self.titoli = {}
        self.avviso = ""
        self.foto = {}
        self.foto_pronte = queue.Queue()
        self.foto_chieste = set()
        self.scaricafoto = ThreadPoolExecutor(4)
        self.s = s = self.winfo_fpixels("1i") / 96
        self.geometry(f"{int(1120 * s)}x{int(820 * s)}")
        self.minsize(int(1000 * s), int(640 * s))
        self.immagini = {}
        Avvisi.app = self
        self.gb, self.filo_spazio = -1, None
        self.stile()
        try:
            self.iconbitmap(default=ICONA + ".ico")
        except tk.TclError:
            pass
        self.scura(self)
        u = lambda n: int(n * s)
        px = u(22)

        testa = ttk.Frame(self, padding=(px, u(18), px, u(14)))
        testa.pack(fill="x")
        if os.path.exists(ICONA + ".png"):
            self.logo = ImageTk.PhotoImage(Image.open(ICONA + ".png").resize((u(52), u(52)), Image.LANCZOS))
            ttk.Label(testa, image=self.logo).pack(side="left", padx=(0, u(14)))
        nomi = ttk.Frame(testa)
        nomi.pack(side="left")
        ttk.Label(nomi, text="Scarica da YouTube", font=(FORTE, 19)).pack(anchor="w")
        ttk.Label(nomi, text=f"Video, playlist e musica, fino a 8K  ·  v{VERSIONE}", style="Tenue.TLabel").pack(anchor="w")
        self.bottone(testa, "Apri cartella", "cartella", self.apri_cartella).pack(side="right")
        self.b_agg = self.bottone(testa, "Aggiorna", "aggiorna", self.aggiorna)
        self.b_agg.pack(side="right", padx=u(8))
        self.b_seguite = self.bottone(testa, "Playlist seguite", "lista", self.apri_seguite)
        self.b_seguite.pack(side="right")

        alto = ttk.Frame(self, style="Card.TFrame", padding=(u(20), u(18)))
        alto.pack(fill="x", padx=px)
        riga = ttk.Frame(alto, style="Dentro.TFrame")
        riga.pack(fill="x")
        self.link = ttk.Entry(riga, font=(FONT, 11))
        self.link.pack(side="left", fill="both", expand=True)
        self.link.bind("<Return>", lambda e: self.avvia())
        self.bottone(riga, "Incolla", "incolla", self.incolla, "Card.TButton").pack(side="left", padx=u(10))
        self.in_pausa = False
        self.b_avvia = self.bottone(riga, "Scarica", "scarica", self.avvia, "Accento.TButton")
        self.b_avvia.pack(side="left")
        self.b_ferma = self.bottone(riga, "Ferma", "ferma", self.ferma, "Card.TButton")
        self.b_ferma.configure(state="disabled")
        self.b_ferma.pack(side="left", padx=(u(10), 0))

        opz = ttk.Frame(alto, style="Dentro.TFrame")
        opz.pack(fill="x", pady=(u(16), 0))

        def gruppo(nome):
            g = ttk.Frame(opz, style="Dentro.TFrame")
            g.pack(side="left", padx=(0, u(22)), anchor="n")
            ttk.Label(g, text=nome, style="CardTenue.TLabel", font=(FONT, 9)).pack(anchor="w", pady=(0, u(4)))
            c = ttk.Frame(g, style="Dentro.TFrame")
            c.pack(anchor="w")
            return c

        g = gruppo("Qualità")
        self.qualita = ttk.Combobox(g, values=list(QUALITA), state="readonly", width=21, height=12)
        self.qualita.set("1080p (consigliata)")
        self.qualita.pack()
        g = gruppo("Video insieme")
        self.insieme = ttk.Combobox(g, values=["1", "2", "3", "4"], state="readonly", width=7)
        self.insieme.set("3")
        self.insieme.pack()
        g = gruppo("Solo un pezzo, es. da 1:20 a 2:05")
        self.da = ttk.Entry(g, width=8, justify="center")
        self.da.pack(side="left")
        ttk.Label(g, text="a", style="CardTenue.TLabel").pack(side="left", padx=u(8))
        self.a = ttk.Entry(g, width=8, justify="center")
        self.a.pack(side="left")
        g = gruppo("Opzioni")
        self.copertina = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="Copertina nei video", variable=self.copertina).pack(side="left", pady=u(6))
        self.account = tk.BooleanVar(value=False)
        ttk.Checkbutton(g, text="Account Firefox", variable=self.account).pack(side="left", padx=(u(18), 0))

        dove = ttk.Frame(alto, style="Dentro.TFrame")
        dove.pack(fill="x", pady=(u(14), 0))
        ttk.Label(dove, text="Salva in", style="CardTenue.TLabel", font=(FONT, 9)).pack(side="left", padx=(0, u(12)))
        self.b_cambia = self.bottone(dove, "Cambia", "cartella", self.cambia_cartella, "Card.TButton")
        self.b_cambia.pack(side="right")
        self.l_dove = ttk.Label(dove, style="Card.TLabel")
        self.l_dove.pack(side="left")
        self.mostra_cartella(leggi_uscita())

        for campo in (self.qualita, self.insieme):
            for tasto in ("<Button-1>", "<Down>", "<space>"):
                campo.bind(tasto, lambda e: self.tendina(e.widget))
            campo.bind("<MouseWheel>", lambda e: "break")  # la rotella non cambia la scelta per sbaglio

        riquadri = ttk.Frame(self, padding=(px, u(12)))
        riquadri.pack(fill="x")
        self.riquadro = {}
        for i, (k, nome, colore) in enumerate((("fatti", "Scaricati", VERDE), ("errori", "Errori", ROSSO),
                                               ("vel", "Velocità", AZZURRO), ("tempo", "Tempo rimasto", GIALLO),
                                               ("limite", "Prima del limite", BLU), ("spazio", "Spazio libero", TENUE))):
            f = ttk.Frame(riquadri, style="Card.TFrame", padding=(u(14), u(12)))
            f.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else u(10), 0))
            riquadri.columnconfigure(i, weight=1, uniform="r")
            ttk.Label(f, text="  " + nome, image=self.icona(k, colore, 13), compound="left", style="CardTenue.TLabel",
                      font=(FONT, 9)).pack(anchor="w")
            self.riquadro[k] = ttk.Label(f, text="–", style="Card.TLabel", font=(FORTE, 15))
            self.riquadro[k].pack(anchor="w", pady=(u(2), 0))

        basso = ttk.Frame(self, padding=(px, u(14), px, u(18)))
        basso.pack(side="bottom", fill="x")
        self.barra = ttk.Progressbar(basso)
        self.barra.pack(fill="x")
        self.info = ttk.Label(basso, text="Incolla un link e premi Scarica.", style="Tenue.TLabel")
        self.info.pack(anchor="w", pady=(u(8), 0))

        mezzo = ttk.Frame(self, style="Card.TFrame", padding=u(10))
        mezzo.pack(fill="both", expand=True, padx=px)
        self.lista = ttk.Treeview(mezzo, columns=("durata", "stato"), show="tree headings", selectmode="extended")
        self.lista.heading("#0", text=" Titolo", anchor="w")
        self.lista.heading("durata", text="Durata", anchor="w")
        self.lista.heading("stato", text="Stato", anchor="w")
        self.lista.column("#0", width=u(690), minwidth=u(300))
        self.lista.column("durata", width=u(80), stretch=False)
        self.lista.column("stato", width=u(260), minwidth=u(220))
        sb = ttk.Scrollbar(mezzo, command=self.lista.yview)
        self.lista.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(u(6), 0))
        self.lista.pack(side="left", fill="both", expand=True)
        for nome, colore in (("fatto", VERDE), ("errore", ROSSO), ("lavoro", BLU)):
            self.lista.tag_configure(nome, foreground=colore)
        self.vuoto = ttk.Frame(self.lista, style="Dentro.TFrame")
        ttk.Label(self.vuoto, image=self.icona("scarica", BORDO, 44), style="Card.TLabel").pack()
        ttk.Label(self.vuoto, text="Qui compaiono i tuoi video", style="Card.TLabel", font=(FORTE, 13)).pack(pady=(u(12), u(2)))
        ttk.Label(self.vuoto, text="Copia il link da YouTube, premi Incolla e poi Scarica", style="CardTenue.TLabel").pack()
        self.vuoto.place(relx=0.5, rely=0.5, anchor="center")

        self.vuota = ImageTk.PhotoImage(forma(u(80), u(45), u(7), CAMPO))
        self.after(400, self.miniature)
        self.after(200, self.margine)
        self.after(1500, self.cerca_aggiornamento)
        self.menu = tk.Menu(self, tearoff=False, bg=PANNELLO, fg=TESTO, activebackground="#2c3a5c", activeforeground="white",
                            disabledforeground=SPENTO, bd=0, activeborderwidth=int(5 * s), font=(FONT, 10), relief="flat")
        self.menu.add_command(label="Apri file", command=self.apri_file)
        self.menu.add_command(label="Scarica di nuovo", command=self.riscarica)
        self.menu.add_command(label="Copia link", command=self.copia_link)
        self.lista.bind("<Button-3>", self.mostra_menu)
        self.lista.bind("<Double-1>", lambda e: self.lista.identify_row(e.y) and self.apri_file())

        self.protocol("WM_DELETE_WINDOW", self.esci)
        self.incolla(silenzioso=True)
        self.after(150, self.controlla)
        self.spazio()

    def icona(self, nome, colore, lato):
        """Icona di Windows 11 disegnata nel colore e nella misura voluti."""
        chiave = (nome, colore, lato)
        if chiave not in self.immagini:
            n = int(lato * self.s)
            im = Image.new("RGBA", (n * 4, n * 4), rgb(colore) + (0,))
            for file in ("SegoeIcons.ttf", "segmdl2.ttf"):
                try:
                    ImageDraw.Draw(im).text((n * 2, n * 2), chr(ICONE[nome]), font=ImageFont.truetype(file, n * 4), fill=colore, anchor="mm")
                    break
                except OSError:
                    continue
            self.immagini[chiave] = ImageTk.PhotoImage(im.resize((n, n), Image.LANCZOS))
        return self.immagini[chiave]

    def tendina(self, campo):
        """Apre le scelte di un campo in un riquadro arrotondato, al posto dell'elenco vecchio stile."""
        u = lambda n: int(n * self.s)
        f = tk.Toplevel(self, bg=CAMPO, padx=u(6), pady=u(6))
        f.withdraw()
        f.overrideredirect(True)
        scelte, voci = list(campo["values"]), []
        pos = [scelte.index(campo.get()) if campo.get() in scelte else 0]

        def segna(i):
            pos[0] = i % len(voci)
            for n, v in enumerate(voci):
                v.configure(bg="#2c3a5c" if n == pos[0] else CAMPO)

        def prendi(i):
            campo.set(scelte[i])
            f.destroy()
            campo.focus_set()

        for i, nome in enumerate(scelte):
            v = tk.Label(f, text=("✓  " if i == pos[0] else "     ") + nome, anchor="w", bg=CAMPO, fg=TESTO, font=(FONT, 10), padx=u(8), pady=u(6))
            v.pack(fill="x")
            v.bind("<Enter>", lambda e, i=i: segna(i))
            v.bind("<ButtonRelease-1>", lambda e, i=i: prendi(i))
            voci.append(v)
        segna(pos[0])
        f.bind("<Up>", lambda e: segna(pos[0] - 1))
        f.bind("<Down>", lambda e: segna(pos[0] + 1))
        f.bind("<Return>", lambda e: prendi(pos[0]))
        f.bind("<Escape>", lambda e: f.destroy())
        f.bind("<FocusOut>", lambda e: f.destroy())
        f.update_idletasks()
        f.geometry(f"{max(campo.winfo_width(), f.winfo_reqwidth())}x{f.winfo_reqheight()}+{campo.winfo_rootx()}+{campo.winfo_rooty() + campo.winfo_height() + u(4)}")
        f.deiconify()
        try:  # angoli arrotondati di Windows 11
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(f.winfo_id()) or f.winfo_id(), 33, ctypes.byref(ctypes.c_int(2)), 4)
        except (AttributeError, OSError):
            pass
        f.focus_force()
        return "break"

    def bottone(self, dove, testo, icona, comando, stile="TButton"):
        chiaro = "#ffffff" if "Accento" in stile else TESTO
        return ttk.Button(dove, text=" " + testo, compound="left", style=stile, command=comando,
                          image=(self.icona(icona, chiaro, 15), "disabled", self.icona(icona, SPENTO, 15)))

    def stile(self):
        s = self.s
        u = lambda n: max(1, int(n * s))
        self.configure(bg=SFONDO)
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=SFONDO, foreground=TESTO, fieldbackground=CAMPO, insertcolor=TESTO, selectbackground=AZZURRO,
                     selectforeground="white", font=(FONT, 10), borderwidth=0, focuscolor=SFONDO)

        def pezzo(nome, normale, *stati, bordo=12, **kw):
            foto = [ImageTk.PhotoImage(normale)] + [ImageTk.PhotoImage(i) for _, i in stati]
            self.immagini[nome] = foto  # senza un riferimento Tk le perde
            st.element_create(nome, "image", foto[0], *[(stato, f) for (stato, _), f in zip(stati, foto[1:])],
                              border=u(bordo) if isinstance(bordo, (int, float)) else bordo, **({"sticky": "nswe"} | kw))

        n, g = u(40), u(10)
        h = u(44)  # alta quanto il pulsante, così la sfumatura non si ripete
        pezzo("Bot.sfondo", forma(n, h, g, "#262c3c", "#1f2432", "#343d54"),
              ("disabled", forma(n, h, g, "#161a25", None, "#222838")), ("pressed", forma(n, h, g, "#1a1f2b", None, "#343d54")),
              ("active", forma(n, h, g, "#313a50", "#2a3143", "#465171")), ("focus", forma(n, h, g, "#262c3c", "#1f2432", AZZURRO)))
        pezzo("Acc.sfondo", forma(n, h, g, ROSSO1, ROSSO2, "#f75a6e"),
              ("disabled", forma(n, h, g, "#161a25", None, "#222838")), ("pressed", forma(n, h, g, ROSSO2, "#b01232")),
              ("active", forma(n, h, g, "#ff5066", "#e02547", "#ff8292")), ("focus", forma(n, h, g, ROSSO1, ROSSO2, "#ffd0d6")))
        for nome, sfondo, elemento in (("TButton", SFONDO, "Bot"), ("Card.TButton", PANNELLO, "Bot"), ("Accento.TButton", PANNELLO, "Acc")):
            st.layout(nome, [(elemento + ".sfondo", {"sticky": "nswe", "children": [
                ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": ""})]})]})])
            st.configure(nome, background=sfondo, padding=(u(6), u(-1)), font=(FORTE, 10), anchor="center")
            st.map(nome, background=[], foreground=[("disabled", SPENTO)])
        st.configure("Accento.TButton", foreground="white", padding=(u(14), u(-1)))

        pezzo("Card.sfondo", forma(u(48), u(48), u(14), PANNELLO, None, "#222839"), bordo=16)
        st.layout("Card.TFrame", [("Card.sfondo", {"sticky": "nswe"})])
        st.configure("Card.TFrame", background=SFONDO)
        st.configure("Dentro.TFrame", background=PANNELLO)
        st.configure("Tenue.TLabel", foreground=TENUE)
        st.configure("Card.TLabel", background=PANNELLO)
        st.configure("CardTenue.TLabel", background=PANNELLO, foreground=TENUE)

        pezzo("Campo.sfondo", forma(n, n, g, CAMPO, None, BORDO), ("focus", forma(n, n, g, CAMPO, None, AZZURRO, 2)),
              ("active", forma(n, n, g, CAMPO, None, "#465171")))
        st.layout("TEntry", [("Campo.sfondo", {"sticky": "nswe", "children": [
            ("Entry.padding", {"sticky": "nswe", "children": [("Entry.textarea", {"sticky": "nswe"})]})]})])
        st.configure("TEntry", background=PANNELLO, padding=(u(2), u(-2)))
        freccia = Image.new("RGBA", (u(26) * 4, u(12) * 4), rgb(TENUE) + (0,))
        a, b = freccia.width / 2, freccia.height / 2
        ImageDraw.Draw(freccia).line([(a - u(5) * 4, b - u(2) * 4), (a, b + u(3) * 4), (a + u(5) * 4, b - u(2) * 4)], fill=TENUE, width=u(1.6) * 4, joint="curve")
        pezzo("Giu.freccia", freccia.resize((u(26), u(12)), Image.LANCZOS), bordo=0, sticky="")
        st.layout("TCombobox", [("Campo.sfondo", {"sticky": "nswe", "children": [
            ("Giu.freccia", {"side": "right", "sticky": ""}),
            ("Combobox.padding", {"sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]})]})])
        st.configure("TCombobox", background=PANNELLO, padding=(u(2), u(-2)))
        fermo = [("active", PANNELLO), ("pressed", PANNELLO), ("focus", PANNELLO), ("readonly", PANNELLO)]
        st.map("TEntry", background=fermo)
        st.map("TCombobox", background=fermo, foreground=[("readonly", TESTO)], selectbackground=[("readonly", CAMPO)], selectforeground=[("readonly", TESTO)])
        for k, v in (("background", CAMPO), ("foreground", TESTO), ("selectBackground", AZZURRO), ("selectForeground", "white"),
                     ("borderWidth", 0), ("font", (FONT, 10))):
            self.option_add("*TCombobox*Listbox." + k, v)

        def interruttore(acceso, sopra=False):
            w, h = u(38), u(21)
            im = forma(w, h, h // 2, AZZURRO if acceso else ("#39425a" if sopra else BORDO))
            palla = forma(h - u(6), h - u(6), (h - u(6)) // 2, "#ffffff" if acceso else "#b4bccf")
            im.alpha_composite(palla, (w - palla.width - u(3) if acceso else u(3), u(3)))
            con_spazio = Image.new("RGBA", (w + u(9), h), (0, 0, 0, 0))
            con_spazio.paste(im, (0, 0))
            return con_spazio

        pezzo("Int.levetta", interruttore(False), ("selected", interruttore(True)), ("active", interruttore(False, True)), bordo=0, sticky="w")
        st.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
            ("Int.levetta", {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
        st.configure("TCheckbutton", background=PANNELLO)
        st.map("TCheckbutton", background=[])

        b = u(10)
        pezzo("Bar.trough", forma(u(40), b, b // 2, CAMPO), bordo=(b // 2, 0))
        pezzo("Bar.pbar", forma(u(40), b, b // 2, "#5ea2ff", "#2f74ea"), bordo=(b // 2, 0))
        st.layout("Horizontal.TProgressbar", [("Bar.trough", {"sticky": "we", "children": [("Bar.pbar", {"side": "left", "sticky": ""})]})])
        st.configure("Horizontal.TProgressbar", background=SFONDO, troughcolor=SFONDO)
        pezzo("Scor.pollice", forma(u(8), u(40), u(4), BORDO), ("disabled", forma(u(8), u(40), u(4), PANNELLO)),
              ("active", forma(u(8), u(40), u(4), "#4d5a7c")), bordo=(0, u(5)))
        st.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [("Scor.pollice", {"expand": 1, "sticky": "nswe"})]})])
        st.configure("Vertical.TScrollbar", troughcolor=PANNELLO, background=PANNELLO, bordercolor=PANNELLO, lightcolor=PANNELLO, darkcolor=PANNELLO)

        st.configure("Treeview", background=PANNELLO, fieldbackground=PANNELLO, rowheight=u(57), borderwidth=0, indent=0)
        st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.map("Treeview", background=[("selected", "#26314b")], foreground=[])
        st.configure("Treeview.Heading", background=PANNELLO, foreground=TENUE, relief="flat", padding=(u(6), u(6)), font=(FONT, 9))
        st.map("Treeview.Heading", background=[("active", PANNELLO)])
        st.layout("Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
            ("Treeitem.image", {"side": "left", "sticky": ""}), ("Treeitem.text", {"side": "left", "sticky": ""})]})])
        st.configure("Treeview.Item", padding=(u(6), 0))

    @staticmethod
    def scura(finestra):
        """Barra del titolo scura come il resto."""
        try:
            finestra.update_idletasks()
            h = ctypes.windll.user32.GetParent(finestra.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 20, ctypes.byref(ctypes.c_int(1)), 4)
            r, g, b = rgb(SFONDO)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 35, ctypes.byref(ctypes.c_int(r | g << 8 | b << 16)), 4)
        except (AttributeError, OSError):
            pass

    def margine(self):
        """Quanti video si possono ancora scaricare in quest'ora senza arrivare al limite di YouTube."""
        m = self.motore
        per_video = MODI[0][0] + (6 if (m.account if m else self.account.get()) else 0)
        libere, _ = (m.ritmo if m else Ritmo()).attesa_per(0)
        restano, pieno = libere // per_video, RICHIESTE_ORA // per_video
        ferma = max(m.pausa_fino, m.ritmo_fino) - time.time() if m else 0
        if ferma > 0:  # dopo un blocco di YouTube può servire altro tempo perché si liberi il conteggio dell'app
            ferma = m.ritmo.piano(1, m.costo, m.pausa_fino)[0][0] - time.time()
        if m and m.forzato:
            testo, colore = "Senza freno", GIALLO
        elif ferma > 0:
            testo, colore = f"Pausa {int(ferma / 60) + 1} min", ROSSO
        else:
            testo, colore = f"{restano} video", ROSSO if not restano else GIALLO if restano < pieno / 5 else TESTO
        self.riquadro["limite"].configure(text=testo, foreground=colore)
        if m and self.inizio:
            mancano = sum(s not in ("gia", "fatto", "errore") for s in self.stati.values())
            if m.pausa_fino > time.time():
                self.avvisa_una_volta(f"blocco{m.blocchi}", "YouTube ha messo un limite" if m.blocchi < 2 else "YouTube blocca ancora", f"Mi fermo e riparto da solo tra {int(ferma / 60) + 1} min. Mancano {mancano} video.")
            elif m.ritmo_fino > time.time():
                self.avvisa_una_volta("pausa", "Pausa per non farmi bloccare", f"Riparto da solo tra {int(ferma / 60) + 1} min. Mancano {mancano} video.")
            elif not m.forzato and restano < pieno / 5 and mancano > restano:
                self.avvisa_una_volta("vicino", "Vicino al limite di YouTube", f"Ancora circa {restano} video, poi faccio una pausa e riparto da solo. Ne mancano {mancano}.")
        self.after(1000, self.margine)

    def avvisa_una_volta(self, tipo, titolo, testo):
        if tipo not in self.avvisati:
            self.avvisati.add(tipo)
            avvisa(titolo, testo)

    def spazio(self):
        # in un filo a parte: un disco di rete spento farebbe aspettare la finestra
        def leggi(dove=USCITA):
            if dove == PARTENZA and not os.path.isdir(dove):
                dove = os.path.splitdrive(dove)[0] + "\\"  # si crea al primo download
            try:
                self.gb = gb_liberi(dove)
            except OSError:
                self.gb = None

        if not (self.filo_spazio and self.filo_spazio.is_alive()):
            self.filo_spazio = threading.Thread(target=leggi, daemon=True)
            self.filo_spazio.start()
        gb = self.gb
        self.riquadro["spazio"].configure(text="non trovo" if gb is None else "…" if gb < 0 else f"{gb:.0f} GB",
                                          foreground=ROSSO if gb is None or 0 <= gb < RISERVA_GB * 2 else TESTO)
        self.after(1000, self.spazio)

    def mostra_cartella(self, cartella):
        global USCITA
        USCITA, self.gb = cartella, -1
        self.l_dove.configure(text=cartella if len(cartella) <= 80 else cartella[:30] + "…" + cartella[-48:])

    def cambia_cartella(self):
        scelta = filedialog.askdirectory(parent=self, title="Dove salvo i download?", initialdir=USCITA if os.path.isdir(USCITA) else os.path.expanduser("~"), mustexist=True)
        if not scelta:
            return
        scelta = os.path.normpath(scelta)
        try:
            prova_scrittura(scelta)
            salva_uscita(scelta)
        except OSError as e:
            messagebox.showerror("Non posso salvare lì", f"{scelta}\n{e.strerror or e}\nScegli un'altra cartella.")
            return
        self.mostra_cartella(scelta)

    def apri_cartella(self):
        try:
            if USCITA == PARTENZA:
                os.makedirs(PARTENZA, exist_ok=True)
            os.startfile(USCITA)
        except OSError:
            messagebox.showerror("Cartella non trovata", f"{USCITA}\nSe è sul server, controlla che sia acceso.")

    def miniature(self):
        """Carica le miniature solo delle righe che si vedono."""
        for _ in range(20):
            try:
                i, dati = self.foto_pronte.get_nowait()
            except queue.Empty:
                break
            try:
                im = Image.open(io.BytesIO(dati)).convert("RGBA").resize((int(80 * self.s), int(45 * self.s)), Image.LANCZOS)
                im.putalpha(forma(*im.size, int(7 * self.s), CAMPO).getchannel("A"))
                self.foto[i] = ImageTk.PhotoImage(im)
                if self.lista.exists(i):
                    self.lista.item(i, image=self.foto[i])
            except (OSError, ValueError):
                pass
        alta_riga = int(57 * self.s)
        for y in range(alta_riga // 2, self.lista.winfo_height() + alta_riga, alta_riga):
            i = self.lista.identify_row(y)
            if i and i not in self.foto_chieste and re.fullmatch(r"[\w-]{11}", i):
                self.foto_chieste.add(i)
                self.scaricafoto.submit(self.prendi_foto, i)
        self.after(250, self.miniature)

    def prendi_foto(self, i):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{i}/mqdefault.jpg", timeout=10) as f:
                self.foto_pronte.put((i, f.read()))
        except OSError:
            pass

    def incolla(self, silenzioso=False):
        try:
            t = self.clipboard_get().strip()
        except tk.TclError:
            return
        if silenzioso and not re.match(r"https?://\S*(youtube\.com|youtu\.be)/\S+$", t):
            return
        self.link.delete(0, "end")
        self.link.insert(0, t)

    def avvia(self):
        url = self.link.get().strip()
        if self.motore:
            return
        if not re.match(r"https?://\S+$", url):
            messagebox.showinfo("Link mancante", "Incolla prima il link di un video o di una playlist.")
            return
        pezzo = None
        if self.da.get().strip() or self.a.get().strip():
            da, a = secondi(self.da.get() or "0"), secondi(self.a.get())
            if da is None or a is None or a <= da:
                messagebox.showinfo("Controlla i tempi", "Scrivi i tempi così: da 1:20 a 2:05. Il secondo deve venire dopo il primo.")
                return
            pezzo = (da, a)
        self.parti(lambda m: self._giro(m, [url], False), pezzo=pezzo)

    def parti(self, lavoro, pulisci=True, pezzo=None):
        if pulisci:
            self.lista.delete(*self.lista.get_children())
            self.vuoto.place_forget()
            self.stati, self.video, self.saltati, self.gia_prima = {}, {}, 0, 0
            self.barra.configure(mode="indeterminate")
            self.barra.start(12)
            self.info.configure(text="Leggo la lista dei video…")
        self.inizio = 0 if pulisci else time.time()
        for b in (self.b_avvia, self.b_agg):
            b.configure(state="disabled")
        self.b_ferma.configure(state="normal")
        self.b_cambia.configure(state="disabled")
        resta_sveglio(True)
        self.avvisati = set()
        self.motore = m = Motore(self.qualita.get(), int(self.insieme.get()), self.account.get(), self.copertina.get(), pezzo)

        def giro():
            try:
                try:
                    if USCITA == PARTENZA:
                        os.makedirs(PARTENZA, exist_ok=True)
                    prova_scrittura(USCITA)
                except OSError as e:
                    raise RuntimeError(f"Non riesco a salvare in {USCITA}\n{e.strerror or e}\nSe è sul server controlla che sia acceso, oppure premi Cambia.")
                lavoro(m)
            except Exception as e:
                m.eventi.put(("guasto", str(e)))
            m.eventi.put(("fine",))

        threading.Thread(target=giro, daemon=True).start()

    @staticmethod
    def _giro(m, urls, solo_nuovi):
        """Legge una o più playlist e scarica quello che manca."""
        fatti, tutti, visti = leggi_archivio(m.qualita), [], set()
        saltati = prima = 0
        guasti = []
        for url in urls:
            try:
                r = m.leggi_lista(url)
            except Exception as e:
                guasti.append(f"{url}\n{e}")
                continue
            if r is None:
                return
            nome, video, n = r
            if m.pezzo:
                if len(video) != 1 or nome != "Video singoli":
                    raise RuntimeError("«Solo un pezzo» funziona con il link di un video singolo, non con una playlist.\n"
                                       "Tasto destro sul video che ti interessa, «Copia link», e incolla quello.")
                if video[0]["durata"] and m.pezzo[0] >= video[0]["durata"]:
                    raise RuntimeError(f"Il video dura {orario(video[0]['durata'])}: il pezzo comincia dopo la fine.")
            saltati += n
            m.eventi.put(("titolo", url, nome))
            dove = cartella_di(nome, m.qualita)
            nomi = elenca(dove)
            for v in video:
                if v["id"] in visti:
                    continue
                visti.add(v["id"])
                v["cartella"], v["gia"] = dove, v["id"] in fatti and not m.pezzo
                v["forza"] = bool(m.pezzo)  # un pezzo non segna il video come già scaricato
                if v["gia"] and solo_nuovi:
                    prima += 1
                    continue
                if v["gia"]:
                    v["file"] = trova_file(v, nomi)
                tutti.append(v)
        m.eventi.put(("lista", tutti, saltati, prima))
        m.scarica([v for v in tutti if not v["gia"]])
        if guasti:
            m.eventi.put(("guasto", "\n\n".join(guasti)))

    def mostra_menu(self, e):
        riga = self.lista.identify_row(e.y)
        if not riga:
            return
        if riga not in self.lista.selection():
            self.lista.selection_set(riga)
        n = len(self.lista.selection())
        liberi = any(self.stati.get(i) != "lavoro" for i in self.lista.selection())
        self.menu.entryconfigure(0, state="normal" if n == 1 else "disabled")
        self.menu.entryconfigure(1, label="Scarica di nuovo" + (f" ({n})" if n > 1 else ""), state="normal" if liberi else "disabled")
        self.menu.tk_popup(e.x_root, e.y_root)

    def apri_file(self):
        v = self.video.get((self.lista.selection() or [""])[0])
        if not v:
            return
        f = trova_file(v)
        if f:
            os.startfile(f)
        else:
            messagebox.showinfo("File non trovato", "Il file non è nella cartella: non è ancora scaricato, oppure l'hai spostato o rinominato.")

    def copia_link(self):
        self.clipboard_clear()
        self.clipboard_append("\n".join(self.video[i]["url"] for i in self.lista.selection()))

    def riscarica(self):
        # quelli in coda o in corso arrivano comunque: si rimettono solo quelli chiusi
        scelti = [self.video[i] for i in self.lista.selection() if self.stati.get(i) in ("gia", "fatto", "errore") or not self.motore]
        if not scelti:
            return
        fatti = leggi_archivio(self.motore.qualita if self.motore else self.qualita.get())
        for v in scelti:
            if not self.motore:  # la qualità può essere cambiata: audio e video hanno cartelle separate
                base = re.sub(r" \(audio\)$", "", os.path.basename(v["cartella"]))
                v["cartella"] = cartella_di(base, self.qualita.get())
            v["forza"] = v["id"] in fatti
            v["file"] = None
            self.stati[v["id"]] = "attesa"
            self.lista.set(v["id"], "stato", "In coda")
            self.lista.item(v["id"], tags=())
        if self.motore:
            for v in scelti:
                self.motore.coda.put(v)
        else:
            self.parti(lambda m: m.scarica(scelti), pulisci=False)

    def apri_seguite(self):
        f = tk.Toplevel(self)
        f.title("Playlist seguite")
        f.transient(self)
        f.configure(bg=SFONDO)
        self.scura(f)
        f.geometry(f"+{self.winfo_rootx() + 60}+{self.winfo_rooty() + 80}")
        u = lambda n: int(n * self.s)
        ttk.Label(f, text="Playlist seguite", font=(FORTE, 15), padding=(u(20), u(16), 0, 0)).pack(anchor="w")
        ttk.Label(f, text="Salvale una volta: poi con un pulsante scarichi solo i video nuovi.", style="Tenue.TLabel",
                  padding=(u(20), u(2), u(20), u(12))).pack(anchor="w")
        c = ttk.Frame(f, style="Card.TFrame", padding=u(12))
        c.pack(fill="both", expand=True, padx=u(20))
        elenco = tk.Listbox(c, width=74, height=9, activestyle="none", selectmode="extended", bg=PANNELLO, fg=TESTO,
                            selectbackground="#26314b", selectforeground="white", highlightthickness=0, bd=0, font=(FONT, 11))
        elenco.pack(fill="both", expand=True)
        dati = leggi_seguite()

        def mostra():
            elenco.delete(0, "end")
            for d in dati:
                elenco.insert("end", d.get("titolo") or d["url"])

        def aggiungi():
            url = self.link.get().strip()
            if not re.match(r"https?://\S*[?&]list=\S+|https?://\S+/(@|channel/)\S+", url):
                messagebox.showinfo("Serve una playlist", "Incolla prima nella finestra principale il link di una playlist.", parent=f)
                return
            if any(d["url"] == url for d in dati):
                messagebox.showinfo("C'è già", "Questa playlist è già tra quelle seguite.", parent=f)
                return
            dati.append({"url": url, "titolo": self.titoli.get(url, "")})
            salva_seguite(dati)
            mostra()

        def togli():
            for i in reversed(elenco.curselection()):
                del dati[i]
            salva_seguite(dati)
            mostra()

        def scarica():
            if self.motore:
                messagebox.showinfo("Un momento", "Aspetta che finisca lo scaricamento in corso.", parent=f)
            elif not dati:
                messagebox.showinfo("Nessuna playlist", "Aggiungi prima una playlist.", parent=f)
            else:
                urls = [dati[i]["url"] for i in elenco.curselection()] or [d["url"] for d in dati]
                f.destroy()
                self.parti(lambda m: self._giro(m, urls, True))

        b = ttk.Frame(f, padding=(u(20), u(14), u(20), u(18)))
        b.pack(fill="x")
        self.bottone(b, "Aggiungi il link attuale", "piu", aggiungi).pack(side="left")
        self.bottone(b, "Togli", "togli", togli).pack(side="left", padx=u(8))
        ttk.Style(self).configure("Fuori.Accento.TButton", background=SFONDO)
        self.bottone(b, "Scarica i video nuovi", "scarica", scarica, "Fuori.Accento.TButton").pack(side="right", padx=(u(40), 0))
        mostra()
        return f

    def controlla(self):
        m = self.motore
        while m:
            try:
                ev = m.eventi.get_nowait()
            except queue.Empty:
                break
            if ev[0] == "lista":
                _, video, self.saltati, self.gia_prima = ev
                for v in video:
                    f = v["gia"]
                    self.video[v["id"]] = v
                    self.stati[v["id"]] = "gia" if f else "attesa"
                    testo = "In coda" if not f else "✓  Già scaricato" if v["file"] else "✓  Già preso (file spostato o cancellato)"
                    self.lista.insert("", "end", iid=v["id"], tags=("fatto",) if f else (), text="  " + v["pre"] + v["titolo"],
                                      image=self.foto.get(v["id"]) or self.vuota,
                                      values=(orario(v["durata"]) if v["durata"] else "", testo))
                ore = sum(v["durata"] for v in video if not v["gia"]) / 3600
                serve = 0 if m.pezzo else ore * GB_ORA.get(m.qualita, 0.15)
                self.avviso = ""
                if serve > gb_liberi() - RISERVA_GB:
                    self.avviso = f" Attenzione: potrebbero servire fino a {serve:.0f} GB, ne hai {gb_liberi():.0f}. Mi fermo prima di riempire il disco."
                nuovi = sum(not v["gia"] for v in video)
                if m.ritmo.attesa_per(nuovi * MODI[0][0])[1]:
                    self.avviso += " Sono più di quanti YouTube ne accetta adesso: farò delle pause e ripartirò da solo."
                self.barra.stop()
                self.barra.configure(mode="determinate", maximum=max(1, len(video)))
                self.inizio = time.time()
            elif ev[0] == "stato":
                _, i, stato, testo = ev
                self.stati[i] = stato
                self.lista.set(i, "stato", {"fatto": "✓  ", "errore": "✕  "}.get(stato, "") + testo)
                self.lista.item(i, tags=(stato,))
                if testo == "Preparo…":
                    self.lista.see(i)
            elif ev[0] == "titolo":
                self.titoli[ev[1]] = ev[2]
                dati = leggi_seguite()
                for d in dati:
                    if d["url"] == ev[1] and d.get("titolo") != ev[2]:
                        d["titolo"] = ev[2]
                        salva_seguite(dati)
            elif ev[0] == "guasto":
                messagebox.showerror("Non riesco a continuare", ev[1])
            elif ev[0] == "fine":
                self.barra.stop()
                self.barra.configure(mode="determinate")
                self.riepilogo(finito=True)
                if not self.stati:
                    self.vuoto.place(relx=0.5, rely=0.5, anchor="center")
                if m.pezzo and "errore" not in self.stati.values():
                    self.da.delete(0, "end")
                    self.a.delete(0, "end")
                if self.stati and not m.stop.is_set():
                    c = list(self.stati.values())
                    err = c.count("errore")
                    titolo = "Cartella non raggiungibile, mi sono fermato" if m.persa else "Disco quasi pieno, mi sono fermato" if m.pieno else "Scaricamento finito"
                    if m.pieno or c.count("fatto") + err:
                        avvisa(titolo, f"Scaricati ora: {c.count('fatto')}. " + (f"Errori: {err}." if err else "Nessun errore."), None if m.pieno or m.persa else SUONO)
                        if not self.focus_displayof():
                            ctypes.windll.user32.FlashWindow(ctypes.windll.user32.GetParent(self.winfo_id()), True)
                self.motore = m = None
                resta_sveglio(False)
                self.b_avvia.configure(state="normal")
                self.b_agg.configure(state="normal")
                self.b_ferma.configure(state="disabled")
                self.b_cambia.configure(state="normal")
        if self.motore and self.inizio:
            self.riepilogo()
        self.after(150, self.controlla)

    def riepilogo(self, finito=False):
        c = {k: list(self.stati.values()).count(k) for k in ("gia", "fatto", "errore")}
        tot, chiusi = len(self.stati), sum(c.values())
        self.barra["value"] = chiusi
        t = f"{c['gia'] + c['fatto']} di {tot} scaricati"
        if c["errore"]:
            t += f", {c['errore']} con errore"
        if self.saltati:
            t += f", {self.saltati} non disponibili su YouTube"
        fatti_ora = c["fatto"] + c["errore"]
        tempo = "calcolo…"
        if finito:
            if self.motore.persa:
                t = f"Mi sono fermato: non riesco a scrivere in {USCITA} ({self.motore.persa}). " + t + ". Sistema e premi Scarica."
            elif self.motore.pieno:
                t = f"Mi sono fermato: sul disco restano meno di {RISERVA_GB} GB. " + t + ". Libera spazio e premi Scarica."
            elif not tot:
                t = "Fermato." if self.motore.stop.is_set() else "Nessun video nuovo." if self.gia_prima else "Nessun video da scaricare."
            elif self.motore.stop.is_set():
                t = "Fermato. " + t + ". Premi Scarica per riprendere."
            else:
                t = "Finito. " + t + (". Premi Scarica per riprovare quelli con errore." if c["errore"] else ".")
            n = sum(self.stati.get(i) == "errore" for i in self.motore.eta)
            if n and not self.motore.account:
                t += f" {n} con limite di età: accendi «Account Firefox» e premi Scarica."
        elif max(self.motore.pausa_fino, self.motore.ritmo_fino) > time.time():
            m = self.motore
            partenze, vuoto = m.ritmo.piano(max(1, tot - chiusi), m.costo, m.pausa_fino)
            primi = sum(p < partenze[0] + 120 for p in partenze)
            tempo = durata((partenze[-1] - time.time()) / 60 + 1)
            fine = f"fine verso le {ore(partenze[-1] + 60)}"
            if m.pausa_fino > time.time():
                t += (f". Blocco di YouTube: riprovo alle {ore(partenze[0])}, {fine}. "
                      f"Per un altro blocco grosso (circa {RICHIESTE_ORA // m.costo} video) aspetta le {ore(max(vuoto, m.pausa_fino))}")
            else:
                t += f". Pausa dell'app, non di YouTube: riparto alle {ore(partenze[0])} con {primi} video, {fine}"
        elif fatti_ora >= 3:
            minuti = (time.time() - self.inizio) / fatti_ora * (tot - chiusi) / 60
            if not self.motore.forzato and tot > chiusi:  # conta anche le pause
                minuti = max(minuti, (self.motore.ritmo.piano(tot - chiusi, self.motore.costo)[0][-1] - time.time()) / 60)
            tempo = durata(minuti)
            t += f". Mancano circa {tempo}"
        if not finito and self.motore.forzato:
            t += ". Vado senza freno: se YouTube blocca mi fermo da solo"
        vel = sum(list(self.motore.velocita.values())) / 1024 ** 2
        for k, testo in (("fatti", f"{c['gia'] + c['fatto']} / {tot}"), ("errori", c["errore"]),
                         ("vel", f"{vel:.1f} MB/s".replace(".", ",") if vel and not finito else "–"),
                         ("tempo", "–" if finito else tempo)):
            self.riquadro[k].configure(text=testo)
        m = self.motore
        self.pulsante_riparti(not finito and not m.stop.is_set() and max(m.pausa_fino, m.ritmo_fino) > time.time())
        self.riquadro["errori"].configure(foreground=ROSSO if c["errore"] else TESTO)
        if self.avviso and not finito and not self.in_pausa and not self.motore.forzato:
            t += "." + self.avviso
        self.info.configure(text=t)

    def pulsante_riparti(self, pausa):
        """Durante una pausa il pulsante Scarica diventa «Riparti ora»."""
        if pausa != self.in_pausa:
            self.in_pausa = pausa
            self.b_avvia.configure(text=" Riparti ora" if pausa else " Scarica", command=self.riparti if pausa else self.avvia,
                                   state="normal" if pausa else "disabled")

    def riparti(self):
        if self.motore:
            self.motore.forza()
            self.riepilogo()

    def ferma(self):
        if self.motore:
            self.b_ferma.configure(state="disabled")
            threading.Thread(target=self.motore.ferma, daemon=True).start()

    def cerca_aggiornamento(self):
        """All'avvio, senza far aspettare: se c'è una versione nuova di yt-dlp accende il pulsante."""
        esiti = queue.Queue()

        def guarda():
            if esiti.empty():
                self.after(300, guarda)
                return
            mia, nuova = esiti.get()
            if mia and versione_num(nuova) > versione_num(mia):
                ttk.Style(self).configure("Fuori.Accento.TButton", background=SFONDO)
                self.b_agg.configure(text=" Aggiorna ora", style="Fuori.Accento.TButton")
                if not self.motore and not self.stati:
                    self.info.configure(text=f"C'è una versione nuova di yt-dlp ({nuova}, tu hai la {mia}): premi Aggiorna ora.")

        threading.Thread(target=lambda: esiti.put(versioni()), daemon=True).start()
        guarda()

    def aggiorna(self):
        self.b_agg.configure(state="disabled")
        self.b_avvia.configure(state="disabled")
        self.info.configure(text="Aggiorno yt-dlp…")

        def fai():
            subprocess.run([YT, "-U"] if YT.startswith(STRUMENTI) else
                           ["winget", "upgrade", "--id", "yt-dlp.yt-dlp", "-e", "--source", "winget", "--disable-interactivity",
                            "--accept-source-agreements", "--accept-package-agreements"], capture_output=True, creationflags=NASCOSTO)
            esiti.put(versioni())

        def guarda():
            if esiti.empty():
                self.after(200, guarda)
                return
            mia, nuova = esiti.get()
            if versione_num(nuova) > versione_num(mia):
                self.info.configure(text=f"Non sono riuscito ad aggiornare yt-dlp: hai la {mia}, c'è la {nuova}. Riprova più tardi.")
            else:
                self.info.configure(text=f"yt-dlp è aggiornato: versione {mia}.")
                self.b_agg.configure(text=" Aggiorna", style="TButton")
            self.b_agg.configure(state="normal")
            self.b_avvia.configure(state="normal")

        esiti = queue.Queue()
        threading.Thread(target=fai, daemon=True).start()
        guarda()

    def esci(self):
        if self.motore:
            if not messagebox.askyesno("Chiudere?", "Sto ancora scaricando. Chiudo? Potrai riprendere con lo stesso link."):
                return
            if self.motore:
                self.motore.ferma()
        self.scaricafoto.shutdown(wait=False, cancel_futures=True)
        self.destroy()


def verifica(esito):
    """«--verifica file»: controlla che il pacchetto sia completo e scrive il risultato (la usa la compilazione)."""
    righe, bene = [f"app {VERSIONE}"], True
    for nome, cmd in (("yt-dlp", [YT, "--version"]), ("ffmpeg", [os.path.join(FFMPEG, "ffmpeg.exe"), "-version"]),
                      ("ffprobe", [os.path.join(FFMPEG, "ffprobe.exe"), "-version"]), ("deno", [DENO, "--version"])):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, creationflags=NASCOSTO)
            righe.append(f"{nome} {'ok' if p.returncode == 0 else 'ERRORE'} {cmd[0]} {p.stdout.splitlines()[0][:60] if p.stdout else ''}")
            bene &= p.returncode == 0
        except (OSError, subprocess.TimeoutExpired) as e:
            righe.append(f"{nome} ERRORE {e}")
            bene = False
    try:
        a = App()
        fine = time.time() + 4
        while time.time() < fine:
            a.update()
            time.sleep(0.02)
        bene &= all(os.path.exists(f) for f in (ICONA + ".ico", ICONA + ".png", SUONO))
        righe.append(f"finestra ok {a.winfo_width()}x{a.winfo_height()}, salva in {USCITA}, dati in {DATI}")
        a.destroy()
    except Exception as e:
        righe.append(f"finestra ERRORE {e!r}")
        bene = False
    with open(esito, "w", encoding="utf-8") as f:
        f.write("\n".join(righe + ["TUTTO OK" if bene else "PROBLEMI"]) + "\n")
    os._exit(0 if bene else 1)


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)  # icona giusta nella barra
    except Exception:
        pass
    if len(sys.argv) == 3 and sys.argv[1] == "--verifica":
        verifica(sys.argv[2])
    App().mainloop()
