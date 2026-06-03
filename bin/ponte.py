# PONTE — il piccolo backend SEMPRE ACCESO del dibattito a round.
#
# Perché esiste: il motore (dibattito_persistente.py) fa UN round e MUORE. Se muore, muore
# anche il mini-server che alimenta la finestra; e una pagina web NON può scrivere file né
# lanciare processi da sola. Serve un processo che NON muore: il ponte.
#
# Cosa fa:
#   - tiene viva la finestra (serve dibattito.html + dibattito.json dal disco), MAI cieca;
#   - espone gli endpoint POST dei comandi del pannello (attivi solo a fine round / pausa):
#       POST /intervieni  (body {testo, da})  -> scrive intervento.txt e lancia UN round
#       POST /prosegui                         -> lancia UN round senza intervento
#       POST /chiudi                           -> stato "chiuso_utente" (End debate)
#   NB: NON esiste un endpoint per svegliare la chat-3: il coordinatore si attiva SOLO quando
#   l'utente preme "Ask coordinator" nella chat di Claude Code (non è il ponte a chiamarlo).
#
# Il ponte lancia il motore con MCD_PONTE=1 così il motore NON riapre server/finestra.
# Un round alla volta (lock). Vive finché non arriva /chiudi (o KeyboardInterrupt).

import os, sys, json, subprocess, threading, time, webbrowser
import http.server, socketserver
from urllib.parse import urlparse

QUI = os.path.dirname(os.path.abspath(__file__))
JSON_FILE = os.path.join(QUI, "dibattito.json")
MOTORE = os.path.join(QUI, "dibattito_persistente.py")
INTERVENTO_FILE = os.path.join(QUI, "intervento.txt")

def _slug():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    return "".join(c for c in sid if c.isalnum() or c in "-_") or "locale"

STOP_FILE = os.path.join(QUI, f"ponte-stop-{_slug()}")
SVEGLIA_FILE = os.path.join(QUI, f"sveglia-coordinatore-{_slug()}")  # Ask coordinator lo scrive; la sentinella lo aspetta

PORTA_BASE = 8777
_lock = threading.Lock()

def _stato_corrente():
    try:
        with open(JSON_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def _in_pausa():
    """I comandi del pannello valgono SOLO a fine round (stato 'pausa'). Se le chat stanno
    ancora parlando (typing/stato 'aperta') il comando viene rifiutato: niente azioni a metà."""
    st = _stato_corrente()
    return st.get("stato") == "pausa"

def _lancia_round():
    """Lancia il motore per UN round (sincrono). MCD_PONTE=1: il motore non apre finestra/server.
    Protetto da lock: un round alla volta (anti doppio-clic)."""
    if not _lock.acquire(blocking=False):
        return False, "un round è già in corso"
    try:
        env = dict(os.environ)
        env["MCD_PONTE"] = "1"
        proc = subprocess.Popen(f'python -u "{MOTORE}"', shell=True, env=env, cwd=QUI)
        proc.wait()
        return True, "round eseguito"
    finally:
        _lock.release()

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=QUI, **k)

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else ""

        # /chiudi è sempre lecito (a fine round). Gli altri solo in pausa.
        if path == "/chiudi":
            try:
                with open(STOP_FILE, "w", encoding="utf-8") as f:
                    f.write("chiuso-da-utente")
            except Exception:
                pass
            st = _stato_corrente()
            if st:
                st["stato"] = "chiuso_utente"
                try:
                    with open(JSON_FILE, "w", encoding="utf-8") as f:
                        json.dump(st, f, ensure_ascii=False)
                except Exception:
                    pass
            return self._json(200, {"ok": True, "msg": "dibattito chiuso dall'utente"})

        if not _in_pausa():
            return self._json(409, {"ok": False, "msg": "le chat stanno ancora parlando: aspetta fine round"})

        if path == "/sveglia":
            # Ask coordinator: scrivo il file che la sentinella (task agganciato della chat-3)
            # sta aspettando. Quando la sentinella lo vede, TERMINA -> la sua fine sveglia la
            # chat-3, che legge il dibattito e riassume. Il dibattito resta in pausa (vivo).
            try:
                with open(SVEGLIA_FILE, "w", encoding="utf-8") as f:
                    f.write("ask")
            except Exception as e:
                return self._json(500, {"ok": False, "msg": f"non scritto: {e}"})
            return self._json(200, {"ok": True, "msg": "coordinatore chiamato"})

        if path == "/prosegui":
            threading.Thread(target=_lancia_round, daemon=True).start()
            return self._json(200, {"ok": True, "msg": "round avviato"})

        if path == "/intervieni":
            try:
                d = json.loads(raw) if raw else {}
            except Exception:
                d = {}
            testo = (d.get("testo") or "").strip()
            da = d.get("da")
            if not testo:
                return self._json(400, {"ok": False, "msg": "testo vuoto"})
            righe = []
            if da in ("c1", "c2"):
                righe.append(f"da: {da}")
            righe.append(testo)
            try:
                with open(INTERVENTO_FILE, "w", encoding="utf-8") as f:
                    f.write("\n".join(righe))
            except Exception as e:
                return self._json(500, {"ok": False, "msg": f"non scritto: {e}"})
            threading.Thread(target=_lancia_round, daemon=True).start()
            return self._json(200, {"ok": True, "msg": "intervento inviato, round avviato"})

        return self._json(404, {"ok": False, "msg": "endpoint sconosciuto"})


def avvia(porta):
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", porta), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd

def apri_popup(url):
    for exe in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]:
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=460,560", "--window-position=900,70"])
                return
            except Exception:
                pass
    webbrowser.open(url)

def main():
    # pulisco un'eventuale firma di stop vecchia (nuovo ponte = nuova vita)
    try:
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
    except Exception:
        pass

    httpd = None; porta = PORTA_BASE
    for p in range(PORTA_BASE, PORTA_BASE + 20):
        try:
            httpd = avvia(p); porta = p; break
        except OSError:
            continue
    if httpd is None:
        print("[ponte] nessuna porta libera"); sys.exit(1)
    url = f"http://localhost:{porta}/dibattito.html"
    print(f"[ponte] backend attivo: {url}")
    apri_popup(url)

    # PRIMO round automatico all'avvio: il dibattito parte subito col primo confronto.
    print("[ponte] primo round...")
    _lancia_round()
    print("[ponte] primo round finito. In ascolto dei comandi del pannello.")

    try:
        while not os.path.exists(STOP_FILE):
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    print("[ponte] stop: chiudo il backend.")

if __name__ == "__main__":
    main()
