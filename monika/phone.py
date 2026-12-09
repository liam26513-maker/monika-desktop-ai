"""Monika on the phone: a small web page with her chibi sprites, served by this app on the home network.

The phone opens http://<PC address>:<port>/?t=<secret> (QR code in the menu). She can be there for a chat, and she decides
herself when to move to the phone and when to come back. Phone chats never get PC tools: text in, text and voice out.
shortcut: plain HTTP on the LAN (the secret travels unencrypted), use Tailscale or similar to reach it away from home.
"""
from __future__ import annotations

import json
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEFAULTS = {"enabled": False, "port": 8765}
SEEN_S = 15          # the page polls every 2 s: silent for longer than this = phone gone
_NAME = re.compile(r"^[A-Z_]{3,20}$")

PAGE = """<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Monika</title><style>
body{margin:0;background:#181422;color:#f6f0fa;font:16px system-ui;display:flex;flex-direction:column;height:100dvh}
#top{text-align:center;padding:10px 0 0}#sp{height:150px;image-rendering:auto}#st{font-size:12px;opacity:.6}
#log{flex:1;overflow:auto;padding:8px 12px;display:flex;flex-direction:column;gap:6px}
.m{max-width:85%;padding:8px 12px;border-radius:14px;line-height:1.35}.me{align-self:flex-end;background:#e76fa7;color:#201020}
.her{align-self:flex-start;background:#2c2540}#bar{display:flex;gap:6px;padding:8px}
#in{flex:1;border:0;border-radius:18px;padding:10px 14px;font:inherit;background:#2c2540;color:inherit}
button{border:0;border-radius:18px;padding:0 16px;background:#e76fa7;font:inherit;color:#201020}</style></head><body>
<div id="top"><img id="sp" src=""><div id="st">...</div><button id="snd" style="margin:4px;padding:4px 12px">Attiva la voce</button></div>
<div id="log"></div><form id="bar"><input id="in" autocomplete="off" placeholder="Scrivi a Monika"><button>Invia</button></form>
<audio id="au"></audio><script>
const T=new URLSearchParams(location.search).get('t'),$=i=>document.getElementById(i);let last=0,voice=false,mouth=0,tag='SMILE',talking=false;
const q=p=>p+(p.includes('?')?'&':'?')+'t='+encodeURIComponent(T);
function face(){$('sp').src=q('/sprite/'+tag+(talking&&mouth?'_talk':'')+'.png')}
setInterval(()=>{if(talking){mouth^=1;face()}},180);
function add(c,t){const d=document.createElement('div');d.className='m '+c;d.textContent=t;$('log').append(d);$('log').scrollTop=1e9}
function show(m){tag=m.tag;add('her',m.text);talking=true;face();let end=()=>{talking=false;mouth=0;face()};
 if(m.audio&&voice){$('au').src=q('/audio/'+m.id);$('au').onended=end;$('au').play().catch(end)}else setTimeout(end,Math.min(6000,m.text.length*55))}
$('snd').onclick=()=>{voice=true;$('au').play().catch(()=>{});$('snd').remove()};
async function poll(){try{const r=await(await fetch(q('/state?since='+last))).json();$('st').textContent=r.here?'Monika è qui con te':'Monika è sul PC, ma puoi scriverle';
 for(const m of r.msgs){last=Math.max(last,m.id);show(m)}}catch(e){$('st').textContent='non raggiungibile'}}
setInterval(poll,2000);poll();face();
$('bar').onsubmit=async e=>{e.preventDefault();const t=$('in').value.trim();if(!t)return;$('in').value='';add('me',t);
 await fetch(q('/say'),{method:'POST',body:JSON.stringify({text:t})})};
</script></body></html>"""


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # no packet is sent: it only picks the outgoing interface
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def addresses() -> list[str]:
    """Every IPv4 address of this PC worth trying from the phone, the default-route one first."""
    out = [lan_ip()]
    try:
        out += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if not a.startswith(("127.", "169.254."))]


class Phone:
    def __init__(self, root: Path, say, sprites: Path | None = None, cfg: dict | None = None):
        """`say(text)` runs on a server thread and returns {"tag", "text", "audio": Path|None}."""
        self.cfg = {**DEFAULTS, **(cfg or {})}
        self.say, self.root = say, Path(root)
        self.sprites = sprites or self.root / "assets" / "sprites_phone"
        f = self.root / "data" / "phone_token.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists():
            f.write_text(secrets.token_urlsafe(16), encoding="utf-8")
        self.token = f.read_text(encoding="utf-8").strip()
        self.here, self.last_seen, self._id = False, 0.0, 0
        self.msgs: list[dict] = []
        self.audio: dict[int, Path] = {}
        self.lock = threading.Lock()
        self.httpd: ThreadingHTTPServer | None = None

    @property
    def port(self) -> int:
        return self.httpd.server_address[1] if self.httpd else int(self.cfg["port"])

    def url(self, ip: str | None = None) -> str:
        return f"http://{ip or lan_ip()}:{self.port}/?t={self.token}"

    def connected(self) -> bool:
        return time.time() - self.last_seen < SEEN_S

    def push(self, tag: str, text: str, audio: Path | None = None) -> None:
        with self.lock:
            self._id += 1
            self.msgs = self.msgs[-30:] + [{"id": self._id, "tag": tag, "text": text, "audio": bool(audio)}]
            if audio:
                self.audio = {**{k: v for k, v in self.audio.items() if k > self._id - 10}, self._id: audio}

    def start(self) -> None:
        if self.httpd:
            return
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def _ok(self) -> bool:
                q = parse_qs(urlparse(self.path).query)
                if secrets.compare_digest(q.get("t", [""])[0], me.token):
                    return True
                self._send(403, b"no", "text/plain")
                return False

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if not self._ok():
                    return
                u = urlparse(self.path)
                if u.path == "/":
                    return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
                if u.path == "/state":
                    me.last_seen = time.time()
                    since = int(parse_qs(u.query).get("since", ["0"])[0] or 0)
                    with me.lock:
                        out = {"here": me.here, "msgs": [m for m in me.msgs if m["id"] > since]}
                    return self._send(200, json.dumps(out).encode(), "application/json")
                if u.path.startswith("/sprite/"):
                    name = u.path[8:].removesuffix(".png")
                    for n in (name, name.removesuffix("_talk"), "SMILE"):
                        f = me.sprites / f"{n}.png"
                        if _NAME.match(n) and f.exists():
                            return self._send(200, f.read_bytes(), "image/png")
                    return self._send(404, b"", "text/plain")
                if u.path.startswith("/audio/"):
                    f = me.audio.get(int(u.path[7:]) if u.path[7:].isdigit() else -1)
                    if f and f.exists():
                        return self._send(200, f.read_bytes(), "audio/mpeg")
                self._send(404, b"", "text/plain")

            def do_POST(self):
                if not self._ok() or urlparse(self.path).path != "/say":
                    return
                try:
                    text = str(json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4000)) or b"{}")["text"]).strip()
                except (ValueError, KeyError):
                    return self._send(400, b"bad", "text/plain")
                if text:
                    threading.Thread(target=me._answer, args=(text[:1000],), daemon=True).start()
                self._send(200, b"ok", "text/plain")

        self.httpd = ThreadingHTTPServer(("0.0.0.0", int(self.cfg["port"])), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def _answer(self, text: str) -> None:
        try:
            r = self.say(text)
            self.push(r["tag"], r["text"], r.get("audio"))
        except Exception:  # noqa: BLE001 - quota or network: tell the phone instead of failing silently
            self.push("CONCERNED", "Scusami, non riesco a risponderti adesso.")

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        self.here = False
