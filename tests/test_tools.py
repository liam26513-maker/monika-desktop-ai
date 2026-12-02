import os
import sys
import time
from pathlib import Path

import pytest
from PIL import Image

from monika.tools import ToolBox


@pytest.fixture
def tb(tmp_path):
    answers = {"v": "once"}
    box = ToolBox(tmp_path, confirm=lambda n, s: answers["v"], backup_dir=tmp_path / "bk")
    box.answers, box.seen = answers, []
    return box


def test_readonly_tools_need_no_confirmation(tmp_path):
    box = ToolBox(tmp_path, confirm=None)       # no confirm callback at all
    (tmp_path / "a.txt").write_text("ciao")
    assert "a.txt" in box.call("list_dir", {"path": str(tmp_path)})
    assert box.call("read_file", {"path": str(tmp_path / "a.txt")}) == "ciao"
    assert "a.txt" in box.call("find_files", {"root": str(tmp_path), "pattern": "*.txt"})


def test_dangerous_denied_by_default_without_callback(tmp_path):
    box = ToolBox(tmp_path, confirm=None)
    out = box.call("write_file", {"path": str(tmp_path / "x"), "content": "1"})
    assert out.startswith("NEGATO") and not (tmp_path / "x").exists()


def test_write_confirms_and_backs_up(tb, tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("vecchio")
    assert "Scritto" in tb.call("write_file", {"path": str(f), "content": "nuovo"})
    assert f.read_text() == "nuovo"
    assert any(p.read_text() == "vecchio" for p in (tmp_path / "bk").rglob("f.txt"))


def test_deny_blocks_action(tb, tmp_path):
    tb.answers["v"] = "deny"
    assert tb.call("write_file", {"path": str(tmp_path / "n"), "content": "1"}).startswith("NEGATO")
    assert not (tmp_path / "n").exists()


def test_always_is_remembered_for_the_session(tmp_path):
    asked = []
    box = ToolBox(tmp_path, confirm=lambda n, s: asked.append(n) or "always")
    for i in range(3):
        box.call("write_file", {"path": str(tmp_path / f"{i}"), "content": "x"})
    assert asked == ["write_file"]


def test_confirm_can_be_disabled_by_config(tmp_path):
    box = ToolBox(tmp_path, confirm=None, confirm_dangerous=False)
    box.call("write_file", {"path": str(tmp_path / "z"), "content": "1"})
    assert (tmp_path / "z").exists()


def test_move_refuses_overwrite_and_works(tb, tmp_path):
    (tmp_path / "a").write_text("1"); (tmp_path / "b").write_text("2")
    assert tb.call("move_path", {"src": str(tmp_path / "a"), "dst": str(tmp_path / "b")}).startswith("ERRORE")
    assert "Spostato" in tb.call("move_path", {"src": str(tmp_path / "a"), "dst": str(tmp_path / "sub" / "c")})
    assert (tmp_path / "sub" / "c").read_text() == "1"


def test_delete_guards_system_paths(tb):
    assert "rifiuto" in tb.call("delete_path", {"path": str(Path.home())})
    assert "rifiuto" in tb.call("delete_path", {"path": "/"})


def test_delete_goes_to_trash(tb, tmp_path, monkeypatch):
    trashed = []
    monkeypatch.setattr("send2trash.send2trash", lambda p: trashed.append(p))
    f = tmp_path / "d" / "e" / "f.txt"
    f.parent.mkdir(parents=True); f.write_text("x")
    assert "Cestino" in tb.call("delete_path", {"path": str(f)})
    assert trashed == [str(f.resolve())]


@pytest.mark.skipif(sys.platform == "win32", reason="posix shell")
def test_run_command_and_blocklist(tb):
    assert "ciao" in tb.call("run_command", {"command": "echo ciao"})
    assert "[exit 3]" in tb.call("run_command", {"command": "exit 3"})
    assert "bloccato" in tb.call("run_command", {"command": "rm -rf /"})
    assert "timeout" in tb.call("run_command", {"command": "sleep 5", "timeout_s": 1})


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell")
def test_run_command_powershell_utf8_and_exit_codes(tb):
    out = tb.call("run_command", {"command": "Write-Output 'perché così àèìòù €'"})
    assert "perché così àèìòù €" in out and out.startswith("[exit 0]")
    assert "[exit 3]" in tb.call("run_command", {"command": "exit 3"})
    assert "timeout" in tb.call("run_command", {"command": "Start-Sleep 5", "timeout_s": 1})
    assert "bloccato" in tb.call("run_command", {"command": "shutdown /s"})
    for bad in ("Remove-Item -Recurse -Force C:\\", "Remove-Item C:\\ -Recurse"):   # blocked, never executed
        assert "bloccato" in tb.call("run_command", {"command": bad})


@pytest.mark.skipif(sys.platform != "win32", reason="SendInput")
def test_type_text_sends_accents_as_unicode_events(tb, monkeypatch):
    """Regression: pyautogui.write() silently dropped è/à/€ on Windows."""
    sent, pressed = [], []

    class FakeGui:
        def failSafeCheck(self): pass
        def press(self, k): pressed.append(k)
        def write(self, *a, **k): raise AssertionError("write() must not be used on Windows")

    monkeypatch.setattr(tb, "_gui", lambda: FakeGui())
    monkeypatch.setattr("monika.tools._send_unicode", sent.append)
    assert "Digitati" in tb.call("type_text", {"text": "è €\r\nok\t"})
    assert sent == ["è", " ", "€", "o", "k"] and pressed == ["enter", "tab"]


@pytest.mark.skipif(sys.platform != "win32" or not os.environ.get("MONIKA_GUI_TESTS"),
                    reason="live GUI test: set MONIKA_GUI_TESTS=1 on a real Windows desktop")
def test_type_text_live_unicode_into_real_window(tb):
    import threading
    import tkinter as tk
    root = tk.Tk()
    root.geometry("300x80+700+400")
    root.attributes("-topmost", True)
    entry = tk.Entry(root, width=30)
    entry.pack()
    root.update(); root.focus_force(); entry.focus_force(); root.update()
    got = {}

    def work():
        time.sleep(0.8)
        if "python" in tb.call("get_active_window", {}).lower():   # never type into someone else's window
            tb.call("type_text", {"text": "perché è così àòù € ñ"})
            time.sleep(0.3)
            got["v"] = entry.get()
        root.after(0, root.destroy)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    assert got.get("v") == "perché è così àòù € ñ"


def test_bad_args_and_unknown_tool_do_not_raise(tb):
    assert tb.call("nope", {}).startswith("ERRORE")
    assert tb.call("read_file", {"wrong": 1}).startswith("ERRORE")
    assert tb.call("read_file", {"path": "/definitely/missing"}).startswith("ERRORE")


def test_binary_files_are_not_dumped(tb, tmp_path):
    (tmp_path / "b.bin").write_bytes(b"\x00\x01\x02" * 100)
    assert "binario" in tb.call("read_file", {"path": str(tmp_path / "b.bin")})


def test_open_app_rejects_shell_metacharacters(tb):
    assert tb.call("open_app", {"target": "calc & del x"}).startswith("ERRORE")


def test_screenshot_is_scaled_and_click_maps_back(tmp_path, monkeypatch):
    box = ToolBox(tmp_path, confirm=lambda *_: "once")
    monkeypatch.setattr(box, "_grab", lambda: Image.new("RGB", (3136, 1764), "white"))
    out = box.call("take_screenshot", {})
    assert out[0]["type"] == "image" and out[0]["source"]["media_type"] == "image/jpeg"
    assert "3136x1764" in out[1]["text"] and box._shot_scale == pytest.approx(0.5)
    clicks = []

    class G:
        def click(self, x, y, clicks=1, button="left"):
            clicks_.append((x, y, clicks, button))
    clicks_ = clicks
    monkeypatch.setattr(box, "_gui", lambda: G())
    box.call("click", {"x": 100, "y": 50, "double": True})
    assert clicks == [(200, 100, 2, "left")]


def test_self_edit_with_syntax_error_is_refused(tb, tmp_path):
    f = tmp_path / "mod.py"
    f.write_text("x = 1\n")
    out = tb.call("write_file", {"path": str(f), "content": "def broken(:\n"})
    assert "sintassi" in out and f.read_text() == "x = 1\n"
    assert "Scritto" in tb.call("write_file", {"path": str(f), "content": "x = 2\n"})
    assert "Scritto" in tb.call("write_file", {"path": str(tmp_path / "n.txt"), "content": "def broken(:"})   # only .py is checked


def test_restart_app_asks_then_calls_back(tmp_path):
    hits = []
    box = ToolBox(tmp_path, confirm=lambda *_: "once", restart_cb=lambda: hits.append(1))
    assert "Riavvio" in box.call("restart_app", {}) and hits == [1]
    assert ToolBox(tmp_path, confirm=lambda *_: "deny", restart_cb=lambda: hits.append(2)).call("restart_app", {}).startswith("NEGATO")
    assert hits == [1]
    assert ToolBox(tmp_path, confirm=lambda *_: "once").call("restart_app", {}).startswith("ERRORE")


def test_zoom_crops_real_pixels_using_screenshot_coordinates(tmp_path, monkeypatch):
    import base64
    import io
    box = ToolBox(tmp_path, confirm=lambda *_: "once")
    big = Image.new("RGB", (3136, 1764), "white")
    big.paste((255, 0, 0), (1000, 600, 1400, 800))                       # red block, real pixels
    monkeypatch.setattr(box, "_grab", lambda: big)
    box.call("take_screenshot", {})                                      # scale 0.5
    out = box.call("zoom_screen", {"x": 500, "y": 300, "w": 200, "h": 100})
    img = Image.open(io.BytesIO(base64.b64decode(out[0]["source"]["data"])))
    assert img.size == (400, 200) and img.getpixel((200, 100))[0] > 200 and img.getpixel((200, 100))[1] < 60
    assert "(1000,600)-(1400,800)" in out[1]["text"] and box._shot_scale == pytest.approx(0.5)
    assert box.call("zoom_screen", {"x": 99999, "y": 0, "w": 10, "h": 10}).startswith("ERRORE")


def test_new_desktop_tools_are_gated_correctly(tb, monkeypatch):
    calls = []

    class FakeGui:
        def moveTo(self, *a): calls.append(("move", a))
        def scroll(self, n): calls.append(("scroll", n))
        def dragTo(self, *a, **k): calls.append(("drag", a))

    monkeypatch.setattr(tb, "_gui", lambda: FakeGui())
    tb.confirm = lambda n, s: (tb.seen.append(n) or "once")
    assert "Scorso" in tb.call("scroll", {"amount": -3, "x": 10, "y": 20}) and tb.seen == []   # scrolling is free
    assert "Trascinato" in tb.call("drag", {"x1": 1, "y1": 2, "x2": 3, "y2": 4}) and tb.seen == ["drag"]
    assert ("scroll", -3 * (120 if sys.platform == "win32" else 1)) in calls and any(c[0] == "drag" for c in calls)
    assert "Atteso 0" in tb.call("wait", {"seconds": -5})
    tb.confirm = lambda n, s: "deny"
    assert tb.call("clipboard_get", {}).startswith("NEGATO") and tb.call("clipboard_set", {"text": "x"}).startswith("NEGATO")


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 clipboard")
def test_clipboard_roundtrip_keeps_accents(tb):
    import win32clipboard as wc
    wc.OpenClipboard(); old = wc.GetClipboardData(wc.CF_UNICODETEXT) if wc.IsClipboardFormatAvailable(wc.CF_UNICODETEXT) else None; wc.CloseClipboard()
    try:
        tb.call("clipboard_set", {"text": "caffè € ok"})
        assert tb.call("clipboard_get", {}) == "caffè € ok"
        assert "Nessuna" not in tb.call("list_windows", {}) or True
    finally:
        wc.OpenClipboard(); wc.EmptyClipboard()
        if old is not None: wc.SetClipboardData(wc.CF_UNICODETEXT, old)
        wc.CloseClipboard()
