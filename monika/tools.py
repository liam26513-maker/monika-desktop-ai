"""PC-control tools for the Claude engine. Reading is free; anything that changes state asks the user first."""
from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

MAX_READ = 200_000
MAX_OUT = 8_000

# Defense in depth on top of the confirmation prompt (which shows the exact command).
_BLOCKED_CMD = re.compile(
    r"(rm\s+-\w*r\w*f?\w*\s+(/|~|\*)(\s|$)|mkfs|:\(\)\s*\{|format\s+[a-z]:|del\s+/[sq].*[a-z]:\\|"
    r"remove-item\b(?=.*-recurse)(?=.*\s[a-z]:\\?(\s|$))|\bshutdown\b|reg\s+delete|diskpart|cipher\s+/w)", re.I)
_UNSAFE_TARGET = re.compile(r'[&|<>^%"`\r\n]')
DANGEROUS = {"restart_app", "write_file", "move_path", "delete_path", "run_command", "type_text", "press_keys", "click", "drag",
             "clipboard_get", "clipboard_set"}

Confirm = Callable[[str, str], "str | bool"]   # (tool, human summary) -> "once" | "always" | "deny" | bool


def _tool(name, desc, props, required=()):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props, "required": list(required)}}


_S, _I = {"type": "string"}, {"type": "integer"}
SPECS = [
    _tool("take_screenshot", "Cattura lo schermo e restituisce l'immagine. Usala per 'leggere' ciò che l'utente vede.", {}),
    _tool("zoom_screen", "Ingrandisce una zona dello schermo alla massima risoluzione (per leggere testo piccolo o dettagli). "
          "x,y,w,h sono in coordinate dell'ULTIMO screenshot ricevuto (fanne uno prima se non ne hai).",
          {"x": _I, "y": _I, "w": _I, "h": _I}, ["x", "y", "w", "h"]),
    _tool("get_active_window", "Titolo e programma della finestra attiva.", {}),
    _tool("list_dir", "Elenca file e cartelle di un percorso.", {"path": _S}, ["path"]),
    _tool("read_file", "Legge un file di testo (max 200 KB).", {"path": _S}, ["path"]),
    _tool("find_files", "Cerca file per nome (glob, es. '*.pdf') sotto una cartella.",
          {"root": _S, "pattern": _S, "max_results": _I}, ["root", "pattern"]),
    _tool("open_app", "Apre un programma (es. 'notepad', 'chrome'), un file, una cartella o un URL.", {"target": _S}, ["target"]),
    _tool("write_file", "Crea o sovrascrive un file di testo (se esiste ne salva una copia di sicurezza). Chiede conferma.",
          {"path": _S, "content": _S}, ["path", "content"]),
    _tool("restart_app", "Riavvia Monika (serve dopo aver modificato i tuoi file per applicare le modifiche). Chiede conferma.", {}),
    _tool("move_path", "Sposta o rinomina un file/cartella. Chiede conferma.", {"src": _S, "dst": _S}, ["src", "dst"]),
    _tool("delete_path", "Manda un file/cartella nel Cestino (recuperabile). Chiede conferma.", {"path": _S}, ["path"]),
    _tool("run_command", "Esegue un comando di shell (PowerShell su Windows). Chiede conferma.",
          {"command": _S, "cwd": _S, "timeout_s": _I}, ["command"]),
    _tool("type_text", "Digita testo con la tastiera nella finestra attiva. Chiede conferma.", {"text": _S}, ["text"]),
    _tool("press_keys", "Preme una combinazione di tasti, es. ['ctrl','s']. Chiede conferma.",
          {"keys": {"type": "array", "items": _S}}, ["keys"]),
    _tool("click", "Clic del mouse. x,y sono coordinate nell'ULTIMO screenshot ricevuto. Chiede conferma.",
          {"x": _I, "y": _I, "button": {"type": "string", "enum": ["left", "right"]}, "double": {"type": "boolean"}},
          ["x", "y"]),
    _tool("scroll", "Scorre la rotellina del mouse (positivo = su, negativo = giù), opzionalmente sopra il punto x,y dell'ULTIMO screenshot.",
          {"amount": _I, "x": _I, "y": _I}, ["amount"]),
    _tool("drag", "Trascina col mouse da (x1,y1) a (x2,y2), coordinate dell'ULTIMO screenshot. Chiede conferma.",
          {"x1": _I, "y1": _I, "x2": _I, "y2": _I}, ["x1", "y1", "x2", "y2"]),
    _tool("list_windows", "Elenca i titoli delle finestre aperte e visibili (solo Windows).", {}),
    _tool("focus_window", "Porta in primo piano la prima finestra il cui titolo contiene il testo dato (solo Windows).",
          {"title": _S}, ["title"]),
    _tool("wait", "Attende qualche secondo (max 10), per esempio che un programma finisca di aprirsi.", {"seconds": _I}, ["seconds"]),
    _tool("clipboard_get", "Legge il testo negli appunti. Chiede conferma (potrebbe contenere dati privati).", {}),
    _tool("clipboard_set", "Mette del testo negli appunti. Chiede conferma.", {"text": _S}, ["text"]),
]


def _send_unicode(ch: str) -> None:
    """Type one character as a Unicode key event (Windows SendInput, KEYEVENTF_UNICODE)."""
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class MOUSEINPUT(ctypes.Structure):   # only here so INPUT has the right size on 64-bit
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    raw = ch.encode("utf-16-le")
    units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]   # surrogate pairs = 2 units
    events = []
    for up in (0, 2):   # all key-downs, then all key-ups (KEYEVENTF_KEYUP = 2)
        for cu in units:
            events.append(INPUT(type=1, ki=KEYBDINPUT(0, cu, 0x0004 | up, 0, 0)))   # 1 = INPUT_KEYBOARD, 4 = UNICODE
    arr = (INPUT * len(events))(*events)
    if ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) != len(events):
        raise OSError("SendInput non ha inviato tutti i tasti")


class ToolBox:
    def __init__(self, project_root: Path, confirm: Confirm | None = None, confirm_dangerous: bool = True,
                 backup_dir: Path | None = None, restart_cb: Callable[[], None] | None = None):
        self.root = Path(project_root).resolve()
        self.confirm, self.confirm_dangerous = confirm, confirm_dangerous
        self.backup_dir = Path(backup_dir) if backup_dir else self.root / "data" / "backups"
        self.restart_cb = restart_cb
        self.always: set[str] = set()
        self._shot_scale = 1.0

    # ---- plumbing -----------------------------------------------------------------------------
    def specs(self) -> list[dict]:
        return SPECS

    def describe(self, name: str, args: dict) -> str:
        brief = {k: (str(v)[:60]) for k, v in args.items() if k != "content"}
        return f"{name} {brief}" if brief else name

    def call(self, name: str, args: dict):
        fn = getattr(self, f"t_{name}", None)
        if fn is None:
            return f"ERRORE: strumento sconosciuto '{name}'"
        if name in DANGEROUS and self.confirm_dangerous and name not in self.always:
            summary = self.describe_full(name, args)
            if sys.platform == "win32":
                from .sysinfo import is_admin
                summary = ("⚠ Come AMMINISTRATORE\n" if is_admin() else "") + summary
            verdict = self.confirm(name, summary) if self.confirm else "deny"
            if verdict is True:
                verdict = "once"
            if verdict == "always":
                self.always.add(name)
            elif verdict != "once":
                return "NEGATO: l'utente non ha autorizzato questa azione."
        try:
            return fn(**args)
        except TypeError as e:
            return f"ERRORE: parametri non validi ({e})"
        except Exception as e:  # noqa: BLE001 - tools must never crash the chat loop
            return f"ERRORE: {type(e).__name__}: {e}"

    def describe_full(self, name: str, args: dict) -> str:
        if name == "write_file":
            c = args.get("content", "")
            return f"Scrivere {len(c)} caratteri in:\n{args.get('path')}"
        if name == "run_command":
            return f"Eseguire il comando:\n{args.get('command')}" + (f"\n(in {args['cwd']})" if args.get("cwd") else "")
        if name == "restart_app":
            return "Riavviare Monika per applicare le modifiche."
        if name == "move_path":
            return f"Spostare:\n{args.get('src')}\n→ {args.get('dst')}"
        if name == "delete_path":
            return f"Mandare nel Cestino:\n{args.get('path')}"
        if name == "type_text":
            return f"Digitare nella finestra attiva:\n{args.get('text')}"
        if name == "press_keys":
            return f"Premere: {'+'.join(args.get('keys', []))}"
        if name == "click":
            return f"Cliccare in ({args.get('x')}, {args.get('y')})"
        if name == "drag":
            return f"Trascinare da ({args.get('x1')}, {args.get('y1')}) a ({args.get('x2')}, {args.get('y2')})"
        if name == "clipboard_get":
            return "Leggere il testo negli appunti."
        if name == "clipboard_set":
            return "Mettere negli appunti:\n" + str(args.get("text"))[:300]
        return self.describe(name, args)

    @staticmethod
    def _p(path: str) -> Path:
        return Path(os.path.expandvars(os.path.expanduser(path))).resolve()

    # ---- read-only ------------------------------------------------------------------------------
    def _grab(self):
        import pyautogui  # imported lazily: needs a real display
        return pyautogui.screenshot()

    @staticmethod
    def _fit_jpeg(img, max_side: int = 1568, quality: int = 80):
        """RGB image -> (jpeg bytes, scale applied, final size)."""
        scale = min(1.0, max_side / max(img.size))
        if scale < 1:
            img = img.resize((max(1, int(img.size[0] * scale)), max(1, int(img.size[1] * scale))))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        return buf.getvalue(), scale, img.size

    @staticmethod
    def _image_block(jpeg: bytes) -> dict:
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                            "data": base64.b64encode(jpeg).decode()}}

    def screen_jpeg(self) -> bytes:
        """Current screen as a JPEG for automatic glances (does not touch the click mapping)."""
        return self._fit_jpeg(self._grab().convert("RGB"))[0]

    def t_take_screenshot(self):
        img = self._grab().convert("RGB")
        jpeg, self._shot_scale, size = self._fit_jpeg(img)
        return [self._image_block(jpeg), {"type": "text", "text": f"Schermo {img.size[0]}x{img.size[1]}, immagine {size[0]}x{size[1]}."}]

    def t_zoom_screen(self, x: int, y: int, w: int, h: int):
        img = self._grab().convert("RGB")
        k = self._shot_scale or 1.0
        l, t = max(0, int(x / k)), max(0, int(y / k))
        r, b = min(img.size[0], int((x + w) / k)), min(img.size[1], int((y + h) / k))
        if r - l < 8 or b - t < 8:
            return "ERRORE: zona vuota o fuori dallo schermo."
        crop = img.crop((l, t, r, b))
        jpeg, _, size = self._fit_jpeg(crop, quality=90)
        return [self._image_block(jpeg), {"type": "text", "text": f"Zoom su ({l},{t})-({r},{b}) in pixel reali dello schermo, immagine {size[0]}x{size[1]}."}]

    def t_get_active_window(self):
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            hwnd = u.GetForegroundWindow()
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                import psutil
                proc = psutil.Process(pid.value).name()
            except Exception:  # noqa: BLE001
                proc = "?"
            return f"Finestra attiva: «{buf.value}» (programma: {proc})"
        if sys.platform == "darwin":
            r = subprocess.run(["osascript", "-e", 'tell application "System Events" to get name of first '
                                'application process whose frontmost is true'], capture_output=True, text=True, timeout=5)
            return f"Programma attivo: {r.stdout.strip()}"
        if shutil.which("xdotool"):
            r = subprocess.run(["xdotool", "getactivewindow", "getwindowname"], capture_output=True, text=True, timeout=5)
            return f"Finestra attiva: «{r.stdout.strip()}»"
        return "ERRORE: impossibile leggere la finestra attiva su questo sistema."

    def t_list_dir(self, path: str):
        p = self._p(path)
        if not p.is_dir():
            return f"ERRORE: {p} non è una cartella"
        rows = []
        for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:300]:
            try:
                rows.append(f"{'[D]' if e.is_dir() else '   '} {e.name}" + ("" if e.is_dir() else f"  ({e.stat().st_size} B)"))
            except OSError:
                rows.append(f"    {e.name}  (non leggibile)")
        return f"{p}\n" + "\n".join(rows) if rows else f"{p}\n(vuota)"

    def t_read_file(self, path: str):
        p = self._p(path)
        if not p.is_file():
            return f"ERRORE: {p} non è un file"
        data = p.read_bytes()[:MAX_READ]
        if b"\x00" in data[:2048]:
            return f"ERRORE: {p.name} sembra un file binario"
        return data.decode("utf-8", errors="replace")

    def t_find_files(self, root: str, pattern: str, max_results: int = 50):
        base = self._p(root)
        hits = []
        for hit in base.rglob(pattern):
            hits.append(str(hit))
            if len(hits) >= min(max_results, 200):
                break
        return "\n".join(hits) or "Nessun risultato."

    def t_open_app(self, target: str):
        if _UNSAFE_TARGET.search(target):
            return "ERRORE: nome non valido."
        if sys.platform == "win32":
            if os.path.exists(os.path.expandvars(target)) or re.match(r"^\w+://", target):
                os.startfile(os.path.expandvars(target))  # noqa: S606 - user-requested launch
            else:
                exe = shutil.which(target)
                if exe:
                    subprocess.Popen([exe])  # noqa: S603
                else:  # Start-menu style names ("calc", "ms-settings:", "chrome")
                    subprocess.Popen(["cmd", "/c", "start", "", target])  # noqa: S603,S607
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target] if os.path.exists(target) or "://" in target else ["open", "-a", target])
        else:
            exe = shutil.which(target)
            subprocess.Popen([exe] if exe else ["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Avviato: {target}"

    # ---- state-changing (confirmed in call()) ---------------------------------------------------
    def _backup(self, p: Path) -> str:
        if not p.is_file():
            return ""
        dest = self.backup_dir / time.strftime("%Y%m%d-%H%M%S") / p.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
        return f" (copia di sicurezza: {dest})"

    def t_write_file(self, path: str, content: str):
        p = self._p(path)
        if p.suffix == ".py":   # a typo in her own code must not leave her unable to start
            try:
                compile(content, str(p), "exec")
            except SyntaxError as e:
                return f"ERRORE: il codice Python ha un errore di sintassi (riga {e.lineno}): {e.msg}. File NON scritto."
        note = self._backup(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")
        return f"Scritto {p} ({len(content)} caratteri){note}"

    def t_restart_app(self):
        if self.restart_cb is None:
            return "ERRORE: riavvio non disponibile in questo contesto."
        self.restart_cb()
        return "Riavvio in corso."

    def t_move_path(self, src: str, dst: str):
        s, d = self._p(src), self._p(dst)
        if d.exists():
            return f"ERRORE: la destinazione esiste già: {d}"
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
        return f"Spostato in {d}"

    def t_delete_path(self, path: str):
        p = self._p(path)
        if p == Path.home().resolve() or p.parent == p or len(p.parts) <= 2:
            return "ERRORE: rifiuto di eliminare una cartella di sistema/radice."
        if not p.exists():
            return f"ERRORE: {p} non esiste"
        from send2trash import send2trash
        send2trash(str(p))
        return f"Spostato nel Cestino: {p}"

    def t_run_command(self, command: str, cwd: str | None = None, timeout_s: int = 60):
        if _BLOCKED_CMD.search(command):
            return "ERRORE: comando bloccato per sicurezza."
        if sys.platform == "win32":
            # Force UTF-8 end to end: otherwise accents come back as mojibake (OEM/ANSI code page mismatch).
            command = ("chcp 65001 >$null; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
                       "$OutputEncoding=[Text.UTF8Encoding]::new($false); " + command)
            argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
        else:
            argv = ["bash", "-lc", command]
        try:
            r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               stdin=subprocess.DEVNULL, timeout=max(1, min(timeout_s, 300)),
                               cwd=str(self._p(cwd)) if cwd else None)
        except subprocess.TimeoutExpired:
            return "ERRORE: comando scaduto (timeout)."
        out = (r.stdout + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")).strip()
        return f"[exit {r.returncode}]\n{out[:MAX_OUT]}" + ("\n…(troncato)" if len(out) > MAX_OUT else "")

    def _gui(self):
        import pyautogui
        return pyautogui  # FAILSAFE stays on: slam the mouse into a screen corner to abort

    def t_type_text(self, text: str):
        gui = self._gui()
        if sys.platform == "win32":
            # pyautogui.write() silently drops characters missing from the keyboard layout (è, à, €...):
            # send real Unicode key events instead; Enter/Tab stay real keys.
            for ch in text.replace("\r\n", "\n").replace("\r", "\n"):
                gui.failSafeCheck()   # SendInput bypasses pyautogui's corner abort, so check it ourselves
                if ch == "\n":
                    gui.press("enter")
                elif ch == "\t":
                    gui.press("tab")
                else:
                    _send_unicode(ch)
                time.sleep(0.01)
        else:
            gui.write(text, interval=0.01)
        return f"Digitati {len(text)} caratteri."

    def t_press_keys(self, keys: list):
        self._gui().hotkey(*[str(k).lower() for k in keys])
        return f"Premuto {'+'.join(keys)}"

    def t_click(self, x: int, y: int, button: str = "left", double: bool = False):
        k = self._shot_scale or 1.0
        self._gui().click(int(x / k), int(y / k), clicks=2 if double else 1, button=button)
        return f"Clic {button} in ({x}, {y})"

    def t_scroll(self, amount: int, x: int | None = None, y: int | None = None):
        k = self._shot_scale or 1.0
        gui = self._gui()
        if x is not None and y is not None:
            gui.moveTo(int(x / k), int(y / k))
        # pyautogui counts raw wheel units on Windows (120 = one notch): without this a 'scroll 5' barely moves
        gui.scroll(int(amount) * (120 if sys.platform == "win32" else 1))
        return f"Scorso di {amount}."

    def t_drag(self, x1: int, y1: int, x2: int, y2: int):
        k = self._shot_scale or 1.0
        gui = self._gui()
        gui.moveTo(int(x1 / k), int(y1 / k))
        gui.dragTo(int(x2 / k), int(y2 / k), duration=0.5, button="left")
        return f"Trascinato da ({x1}, {y1}) a ({x2}, {y2})"

    @staticmethod
    def _windows() -> list[tuple[int, str]]:
        import ctypes
        from ctypes import wintypes
        u, out = ctypes.windll.user32, []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, _):
            if u.IsWindowVisible(hwnd):
                n = u.GetWindowTextLengthW(hwnd)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(hwnd, buf, n + 1)
                    out.append((hwnd, buf.value))
            return True

        u.EnumWindows(cb, 0)
        return out

    def t_list_windows(self):
        if sys.platform != "win32":
            return "ERRORE: disponibile solo su Windows."
        return "\n".join(t for _, t in self._windows()) or "Nessuna finestra."

    def t_focus_window(self, title: str):
        if sys.platform != "win32":
            return "ERRORE: disponibile solo su Windows."
        import ctypes
        hit = next(((h, t) for h, t in self._windows() if title.lower() in t.lower()), None)
        if hit is None:
            return f"ERRORE: nessuna finestra con «{title}» nel titolo."
        u = ctypes.windll.user32
        if u.IsIconic(hit[0]):
            u.ShowWindow(hit[0], 9)   # SW_RESTORE
        # Share input state with the current foreground thread so Windows lets us take focus. (A fake Alt tap works too, but it
        # opens the target's menu bar and swallows the next keystrokes: never do that.)
        cur = ctypes.windll.kernel32.GetCurrentThreadId()
        fg_t = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None)
        attached = bool(fg_t and fg_t != cur and u.AttachThreadInput(cur, fg_t, True))
        try:
            u.BringWindowToTop(hit[0])
            u.SetForegroundWindow(hit[0])
        finally:
            if attached:
                u.AttachThreadInput(cur, fg_t, False)
        if u.GetForegroundWindow() != hit[0]:
            return f"ERRORE: Windows non ha permesso di portare «{hit[1]}» in primo piano (programma come amministratore?)."
        return f"In primo piano: «{hit[1]}»"

    def t_wait(self, seconds: int):
        time.sleep(max(0, min(int(seconds), 10)))
        return f"Atteso {max(0, min(int(seconds), 10))} s."

    def t_clipboard_get(self):
        if sys.platform != "win32":
            return "ERRORE: disponibile solo su Windows."
        import win32clipboard as wc
        wc.OpenClipboard()
        try:
            return wc.GetClipboardData(wc.CF_UNICODETEXT)[:MAX_OUT] if wc.IsClipboardFormatAvailable(wc.CF_UNICODETEXT)                 else "Gli appunti non contengono testo."
        finally:
            wc.CloseClipboard()

    def t_clipboard_set(self, text: str):
        if sys.platform != "win32":
            return "ERRORE: disponibile solo su Windows."
        import win32clipboard as wc
        wc.OpenClipboard()
        try:
            wc.EmptyClipboard()
            wc.SetClipboardData(wc.CF_UNICODETEXT, text)
        finally:
            wc.CloseClipboard()
        return f"Messi {len(text)} caratteri negli appunti."
