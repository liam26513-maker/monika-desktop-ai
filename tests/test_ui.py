import json
import time

import pytest
from PySide6.QtGui import QPixmap

from monika.textproc import parse_reply
from monika.ui import MonikaWindow, SpriteBank


class Mem:
    cleared = False
    messages: list = []

    def clear(self):
        self.cleared = True


class Assist:
    toolbox = None

    def __init__(self, raw="[EXCITED] Fatto!"):
        self.memory, self.raw, self.calls = Mem(), raw, []

    def respond(self, text, mode, status=None):
        self.calls.append((text, mode))
        r = parse_reply(self.raw)
        r.engine = "gemini"
        return r


class Speaker:
    status = "edge-tts (test)"

    def __init__(self):
        self.spoken = []

    def preload(self, on_done=None):
        pass

    def speak(self, t):
        self.spoken.append(t)
        return None


def pump(app, seconds=0.0, until=None):
    end = time.time() + max(seconds, 0.01)
    while time.time() < end or (until and not until() and time.time() < end + 5):
        app.processEvents()
        if until and until():
            break


@pytest.fixture
def win(qapp, cfg, tmp_path):
    (tmp_path / "assets" / "sprites").mkdir(parents=True)
    w = MonikaWindow(cfg, Assist(), Speaker(), tmp_path)
    w.show()
    yield w
    w.player.stop()
    w.tray.hide()
    w.close()


def test_greeting_and_placeholder_sprite_when_no_assets(win, qapp):
    assert not win.sprite.icon().isNull()                               # painted placeholder, not a crash
    pump(qapp, until=lambda: not win.type_timer.isActive() and win.bubble.isVisible())
    assert "Giocatore" in win.text.toPlainText() and "[" not in win.text.toPlainText()


def test_saved_position_is_kept_on_screen(win, qapp):
    """Regression (seen on Windows with a changed display scale): an off-screen saved position hid her for good."""
    from PySide6.QtGui import QGuiApplication
    g = QGuiApplication.primaryScreen().availableGeometry()
    win._place([g.left() + 50, g.top() + 20])                       # a sane position is respected
    assert (win.x(), win.y()) == (g.left() + 50, g.top() + 20)
    win._place([g.right() + 3000, g.bottom() + 3000])               # way off-screen -> default corner
    assert g.contains(win.frameGeometry().topLeft()) and g.right() - win.x() < win.width() + 50
    win._place([g.right() - 100, g.top() + 20])                     # partly off-screen -> pulled back inside
    assert win.x() + win.width() <= g.right() + 1


def test_window_is_frameless_translucent_on_top(win):
    from PySide6.QtCore import Qt
    f = win.windowFlags()
    assert f & Qt.FramelessWindowHint and f & Qt.WindowStaysOnTopHint
    assert win.testAttribute(Qt.WA_TranslucentBackground)


def test_send_routes_mode_hides_tag_and_sets_expression(win, qapp):
    win.pill.buttons["smart"].click()
    win.input.setText("apri chrome")
    win.send()
    assert win.tag == "THINKING" and not win.input.isEnabled()
    pump(qapp, until=lambda: win.input.isEnabled())
    assert win.assistant.calls == [("apri chrome", "smart")]
    assert win.tag == "EXCITED" and win.text.toPlainText() == "Fatto!"
    assert win.speaker.spoken[-1] == "Fatto!"


def test_mode_and_mute_persist_to_config(win, tmp_path):
    win.pill.buttons["calm"].click()
    win.toggle_mute()
    saved = json.loads((tmp_path / "config.json").read_text())
    assert saved["mode"] == "calm" and saved["muted"] is True and win.mute.text() == "🔇"
    win.toggle_mute()
    assert json.loads((tmp_path / "config.json").read_text())["muted"] is False


def test_muted_never_calls_tts(win, qapp):
    win.toggle_mute()
    n = len(win.speaker.spoken)
    win.say("[SMILE] ciao")
    pump(qapp, until=lambda: not win.type_timer.isActive())
    assert len(win.speaker.spoken) == n


def test_errors_show_concerned_and_unblock_input(win, qapp):
    def boom(*a, **k):
        raise RuntimeError("niente rete")
    win.assistant.respond = boom
    win.input.setText("ciao"); win.send()
    pump(qapp, until=lambda: win.input.isEnabled())
    assert win.tag == "CONCERNED" and "niente rete" in win.text.toPlainText()


def test_code_goes_to_clipboard_not_bubble(win, qapp):
    from PySide6.QtWidgets import QApplication
    win.say("[SERIOUS] Ecco:\n```python\nprint('ciao')\n```", speak=False)
    pump(qapp, until=lambda: not win.type_timer.isActive())
    assert QApplication.clipboard().text() == "print('ciao')" and "print(" not in win.text.toPlainText()


def test_talking_animation_toggles_while_typing(win, qapp):
    win.muted = True
    win.say("[SMILE] " + "parole " * 30, speak=False)
    seen = set()
    end = time.time() + 1.0
    while time.time() < end:
        qapp.processEvents()
        seen.add(win.mouth_open)
    assert seen == {True, False}


def test_sprite_fallback_chain(qapp, tmp_path):
    from PIL import Image
    Image.new("RGBA", (100, 200), (255, 0, 0, 255)).save(tmp_path / "SMILE.png")
    bank = SpriteBank(tmp_path, 100)
    assert bank.get("SERIOUS").height() == 100                           # missing -> SMILE
    assert bank.get("garbage", talking=True).height() == 100
    empty = SpriteBank(tmp_path / "nope", 100)
    assert not empty.get("SMILE").isNull()                               # placeholder


class FastSpeaker(Speaker):
    def speak(self, t):
        self.spoken.append(t)
        return None


def test_short_reply_is_typed_once_even_after_the_tts_timeout_fires(win, qapp):
    """Regression: audio-ready typed the text, then the 2.5 s fallback timer re-typed it from scratch."""
    starts = []
    orig = win.type_timer.start
    win.type_timer.start = lambda *a, **k: (starts.append(1), orig(*a, **k))[1]
    win.speaker = FastSpeaker()
    win.say("[SMILE] Ciao.")
    pump(qapp, 3.2)
    assert len(starts) == 1 and not win.type_timer.isActive() and win.text.toPlainText() == "Ciao."


def test_shutdown_unblocks_a_worker_waiting_for_confirmation(win, qapp, monkeypatch):
    import threading

    from monika.ui import ConfirmBridge
    monkeypatch.setattr(ConfirmBridge, "_show", lambda self, tool, summary, box: None)   # no real modal dialog in tests
    win.confirm = ConfirmBridge(win)
    out = []
    t = threading.Thread(target=lambda: out.append(win.confirm.ask("write_file", "x")))
    t.start()
    pump(qapp, 0.3)
    assert win.confirm.pending and t.is_alive()
    win.shutdown()
    t.join(3)
    assert out == ["deny"] and not t.is_alive()


def test_window_shrinks_to_small_screens(qapp, cfg, tmp_path, monkeypatch):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QScreen
    monkeypatch.setattr(QScreen, "availableGeometry", lambda self: QRect(0, 0, 1366, 600))
    w = MonikaWindow(cfg, Assist(), Speaker(), tmp_path)
    try:
        assert w.height() <= 600 and w.sprite_h == 470
    finally:
        w.tray.hide()
        w.close()


def test_watch_is_off_by_default_and_glances_only_while_on(win, qapp):
    class A(Assist):
        def glance(self, mode):
            self.calls.append(("glance", mode))
            r = parse_reply("[SMILE] vedo un errore")
            r.engine = "claude"
            return r
    win.assistant = A()
    assert not win.eye.isChecked() and not win.watch_timer.isActive()
    win.eye.setChecked(True)
    assert win.watch_timer.isActive()
    win._glance()
    pump(qapp, until=lambda: not win._glancing)
    pump(qapp, until=lambda: not win.type_timer.isActive())
    assert win.assistant.calls == [("glance", "auto")] and "vedo un errore" in win.text.toPlainText()
    win.eye.setChecked(False)
    assert not win.watch_timer.isActive()


def test_bar_keeps_room_to_type(win):
    """Regression: adding the eye button squeezed the input to 76 px (placeholder cut off)."""
    assert win.input.minimumWidth() >= 110          # offscreen fonts are wider than real ones: check the guarantee, not the pixels
    assert all(win.bar.rect().contains(b.geometry()) for b in (win.input, win.pill, win.eye, win.mute))


def test_outfit_switch_swaps_sprites_persists_and_ignores_unknown(win, qapp, tmp_path):
    from PIL import Image
    for name, color in (("def", (200, 0, 0, 255)), ("santa", (0, 0, 200, 255))):
        d = tmp_path / "assets" / "sprites" / name
        d.mkdir(parents=True)
        Image.new("RGBA", (60, 80), color).save(d / "SMILE.png")
    win.sprites.set_outfit("def")
    win._cache_reset = win.sprites._cache.clear()
    before = win.sprites.get("SMILE").toImage().pixelColor(5, 5).blue()
    win.set_outfit("nonexistent")
    assert win.sprites.outfit == "def"
    win.set_outfit("santa")
    assert win.sprites.outfit == "santa" and win.sprites.get("SMILE").toImage().pixelColor(5, 5).blue() > before
    import json
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["ui"]["outfit"] == "santa"
    win._initiative_tick()                                         # must be safe to call with the real probes


def test_stroking_and_poking_her_changes_the_sprite_then_restores_it(win, qapp):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest
    pump(qapp, until=lambda: not win.type_timer.isActive() and win.bubble.isVisible())
    win.set_expression("SMILE")
    g = win.sprite.geometry()
    y = g.y() + int(g.height() * 0.2)
    xs = [g.x() + int(g.width() * f) for f in (0.35, 0.45, 0.55, 0.65)]
    seen = set()
    for i in range(160):                                       # back-and-forth over the head
        win._on_hover(QPointF(xs[i % 4 if (i // 4) % 2 == 0 else 3 - i % 4], y))
        seen.add(win.tag)
        win.touch._last_t -= 0.04                              # pretend time passes between samples
    assert "SHY" in seen and win.tag in ("SHY", "CONTENT", "LAUGH")
    win.touch._last_t -= 5; win._restore_at = 0                # she stops being stroked
    win._react_tick()
    pump(qapp, 0.05)
    win._react_tick()
    assert win.tag == "SMILE"
    win.touch._last_t = -1e9
    QTest.mouseClick(win, Qt.LeftButton, pos=QPoint(g.x() + g.width() // 2, g.y() + int(g.height() * 0.2)))
    assert win.tag == "SURPRISED"
    win.busy = True                                            # while she is thinking, touch does nothing
    win.set_expression("THINKING")
    win._on_hover(QPointF(xs[0], y))
    assert win.tag == "THINKING"
    win.touch.cfg["enabled"] = False
    win.busy = False


def test_accessories_are_layered_over_the_outfit_and_validated(win, qapp, tmp_path):
    from PIL import Image
    sp = tmp_path / "assets" / "sprites"
    (sp / "def").mkdir(parents=True)
    (sp / "_acc").mkdir()
    Image.new("RGBA", (60, 80), (0, 0, 0, 0)).save(sp / "def" / "SMILE.png")
    Image.new("RGBA", (60, 80), (0, 255, 0, 255)).save(sp / "_acc" / "_hair_back.png")
    Image.new("RGBA", (60, 80), (0, 0, 0, 0)).save(sp / "_acc" / "_hair_front.png")
    for n, col in (("ribbon_red", (255, 0, 0, 255)),):
        Image.new("RGBA", (60, 80), (0, 0, 0, 0)).save(sp / "_acc" / f"{n}_back.png")
        Image.new("RGBA", (60, 80), col).save(sp / "_acc" / f"{n}_front.png")
    win.sprites.set_outfit("def")
    assert win.sprites.layered and win.sprites.get("SMILE").toImage().pixelColor(3, 3).green() == 255   # back hair overlay
    win.set_accessories(["ribbon_red", "not_a_thing"])
    assert win.sprites.accessories == ("ribbon_red",)
    assert win.sprites.get("SMILE").toImage().pixelColor(3, 3).red() == 255                              # "top" accessory over everything
    import json
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))["ui"]["accessories"] == ["ribbon_red"]
    win.set_accessories([])
    assert win.sprites.accessories == ()


def test_doki_event_runs_to_the_end_and_is_remembered(win, qapp, tmp_path):
    win._doki = "sayori"
    win._doki_start()
    assert win.name.text() == "Sayori" and win.busy and not win.input.isEnabled()
    pump(qapp, seconds=25, until=lambda: win._doki is None and win.name.text() == "Monika")
    assert win._doki is None and win.name.text() == "Monika" and win.input.isEnabled()
    assert json.loads((tmp_path / "config.json").read_text())["doki"]["last"] == "sayori"


def test_study_mode_offer_accept_map_board_and_end(win, qapp, tmp_path):
    h0 = win.sprite_h
    win._study_offer("Appunti di biologia")
    assert not win.offer_row.isHidden() and win._offer
    win._study_answer(True)
    assert win._study and win.offer_row.isHidden() and win.sprite_h >= h0 and win._board is not None
    pump(qapp, until=lambda: bool(win.assistant.calls))
    assert "Appunti di biologia" in win.assistant.calls[0][0] and win.assistant.study_topic == "Appunti di biologia"
    win.show_reply(parse_reply("[SMILE] Vediamo.\n[[MAP: ## Cellula]]\n[[BOARD: 1+1=2]]"), speak=False)
    assert "## Cellula" in win._study["path"].read_text(encoding="utf-8") and win._board.board.toPlainText() == "1+1=2"
    win._study_end()
    assert win._study is None and win._board is None and win.sprite_h == h0 and win.assistant.study_topic is None


def test_study_offer_declined_restores_look_and_goes_quiet(win):
    win._study_offer("Ripasso")
    win._study_answer(False)
    assert win._offer is None and win.offer_row.isHidden() and win._look is None
    assert win.detector.feed("Ripasso capitolo 2", __import__("time").time()) is None


def test_real_doki_sprites_are_used_when_installed_and_flat_outfits_skip_hair_overlays(win, qapp, tmp_path):
    from PIL import Image
    sp = tmp_path / "assets" / "sprites"
    for d, col in (("def", (0, 0, 255, 255)), ("doki_sayori", (255, 0, 0, 255)), ("ddlc", (0, 255, 0, 255))):
        (sp / d).mkdir(parents=True)
        Image.new("RGBA", (60, 80), col).save(sp / d / "SMILE.png")
    (sp / "_acc").mkdir()
    Image.new("RGBA", (60, 80), (9, 9, 9, 255)).save(sp / "_acc" / "_hair_back.png")
    for d in ("ddlc", "doki_sayori"):
        (sp / d / "_flat").write_text("x")
    win.sprites.set_outfit("ddlc")
    assert not win.sprites.layered and win.sprites.get("SMILE").toImage().pixelColor(3, 3).green() == 255   # no hair overlay on top
    win.sprites.set_outfit("def")
    assert win.sprites.set_doki("sayori") and win.sprites.get("SMILE").toImage().pixelColor(3, 3).red() == 255
    assert win.sprites.set_doki(None) and win.sprites.get("SMILE").toImage().pixelColor(3, 3).blue() == 255  # back to her own outfit


def test_idle_sprite_changes_when_free_and_not_while_busy(win, qapp):
    win.show()
    win.type_timer.stop()
    win.set_busy(False)
    win.set_expression("SMILE")
    win._idle_sprite_tick()
    assert win.tag != "SMILE"
    win.set_busy(True)
    win.set_expression("SMILE")
    win._idle_sprite_tick()
    assert win.tag == "SMILE"


def test_sense_request_runs_perception_once_and_shows_the_answer(win, qapp):
    from monika.textproc import parse_reply
    asked = []
    win.assistant.perceive = lambda kinds, jpeg=None, a=False: (asked.append((kinds, a)), parse_reply("[SMILE] Vedo due schermi."))[1]
    win.sense_cfg["enabled"] = True
    win.type_timer.stop()
    win.set_busy(False)
    win.show_reply(parse_reply("[SMILE] Guardo.\n[[SENSE: schermi]]"), speak=False)
    pump(qapp, seconds=10, until=lambda: asked and not win._sensing)
    assert asked == [(["schermi"], True)] and not win._sensing


def test_she_moves_to_the_phone_and_back(win, qapp):
    import time as _t
    win.show()
    win.type_timer.stop()
    win.set_busy(False)
    win._phone_go(True)
    assert not win.phone.here                      # no phone connected: she stays
    win.phone.last_seen = _t.time()
    win._phone_go(True)
    pump(qapp, seconds=6, until=lambda: not win.isVisible())
    assert win.phone.here and not win.isVisible() and win.phone.msgs[-1]["text"].startswith("Eccomi")
    win._phone_go(False)
    assert not win.phone.here and win.isVisible()


def test_phone_qr_window_does_not_block_her(win, qapp):
    win.phone.cfg["port"] = 0
    win.phone.start()
    try:
        win._phone_qr()
        assert win._qr_dialog.isVisible() and not win._qr_dialog.isModal()
        win._qr_dialog.close()
    finally:
        win.phone.stop()


def test_board_opens_on_request_and_map_is_rewritten(win, qapp):
    from monika.textproc import parse_reply
    assert win._study is None
    win._study_apply(parse_reply("[SMILE] Ok\n[[MAP: - a]]\n[[BOARD: x+y]]"))
    assert win._study and win._board.board.toPlainText() == "x+y"
    win._study_apply(parse_reply("[SMILE] Riscritta\n[[MAPSET: # Nuovo\n- b]]\n[[BOARD:]]"))
    text = win._study["path"].read_text(encoding="utf-8")
    assert text.startswith("# Nuovo") and "- a" not in text and win._board.board.toPlainText() == ""
    win._study_end()


def test_markdown_block_becomes_the_map_while_studying(win, qapp):
    from monika.textproc import parse_reply
    win._study_start("Dickens", ask=False)
    win._study_apply(parse_reply("[SMILE] Ecco.\n```markdown\n## Nuova\n- x\n```"))
    assert win._study["path"].read_text(encoding="utf-8").startswith("## Nuova")
    win._study_end()


def test_pdf_of_the_map_is_made_next_to_an_editable_copy(win, qapp, tmp_path):
    from monika.textproc import parse_reply
    win.cfg["pdf"] = {"folder": str(tmp_path)}
    win._study_apply(parse_reply("[SMILE] Ecco\n[[MAP: ## Uno\n- a]]\n[[PDF: mappa]]"))
    pump(qapp, seconds=8, until=lambda: any(p.stat().st_size for p in tmp_path.glob("*.pdf")) and any(tmp_path.glob("*.docx")))
    pdf = next(tmp_path.glob("*.pdf"))
    assert pdf.read_bytes()[:4] == b"%PDF" and next(tmp_path.glob("*.docx")).stat().st_size > 1000
    win._study_end()


def test_slow_pc_request_frees_memory_without_closing_anything(win, qapp, monkeypatch):
    from monika import maintenance
    monkeypatch.setattr(maintenance, "trim_ram", lambda: 123)
    win.set_busy(False)
    win.input.setText("il pc va lento")
    win.send()
    pump(qapp, seconds=8, until=lambda: "123 MB" in win._full)
    assert "123 MB" in win._full and not win._cleaning


def test_unticked_items_are_kept_and_remembered_and_plans_can_be_reread(win, qapp, monkeypatch):
    from PySide6.QtCore import Qt
    from monika import maintenance
    ran = []
    monkeypatch.setattr(win, "_maintenance_run", ran.append)
    files = [{"id": f"F{i}", "path": f"C:/x/{i}.txt", "size": 1, "why": "w"} for i in (0, 1)]
    win._maintenance_plan({"delete": files, "disable": [], "close": [], "note": "ecco"})
    d = win._plan_dialog
    d.box.item(1).setCheckState(Qt.Unchecked)
    d.yes.click()
    assert [f["path"] for f in ran[0]["delete"]] == ["C:/x/0.txt"]
    assert maintenance.load_no(win._mfolder())["files"] == ["C:/x/1.txt"]
    win._show_plans()
    assert "piano proposto" in win._plans_dialog.box.toPlainText() and "1 rifiutate" in win._plans_dialog.box.toPlainText()
    win._plans_dialog.close()


def test_network_scan_reports_and_changes_dns_only_on_yes(win, qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from monika import network
    changed = []
    fake = {"link": {"name": "Ethernet", "dns": ["10.0.0.1"], "index": 3}, "wifi": 80, "ping": 25, "used": 0, "hogs": [],
            "speed": 40.0, "dns_now": 90, "dns": {"Cloudflare": 12, "Google": 30, "Quad9": None}}
    monkeypatch.setattr(network, "scan", lambda full=True: fake)
    monkeypatch.setattr(network, "flush", lambda: True)
    monkeypatch.setattr(network, "set_dns", lambda i, ips, backup: changed.append((i, ips[0])) or True)
    win.set_busy(False)
    win.input.setText("velocizza la rete")
    win.send()
    pump(qapp, seconds=8, until=lambda: getattr(win, "_net_box", None) is not None)
    assert "40.0 Mbit/s" in win._net_box.text() and not changed
    win._net_box.button(QMessageBox.Yes).click()
    pump(qapp, seconds=8, until=lambda: bool(changed))
    assert changed == [(3, "1.1.1.1")]
