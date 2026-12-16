"""Transparent always-on-top desktop-pet window (PySide6)."""
from __future__ import annotations

import random
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QMenu,
                               QMessageBox, QPushButton, QSystemTrayIcon, QTabWidget, QTextBrowser, QTextEdit,
                               QToolButton, QVBoxLayout, QWidget)

from . import autostart, dokis, maintenance, network, pdfout, phone, senses, study
from .config import save_user_setting
from . import sysinfo
from .initiative import Initiative
from .router import MODE_LABELS, MODES
from .touch import Touch
from .sprite_recipe import DEFAULT_EXPRESSION, normalize_tag
from .textproc import Reply, parse_reply

ACCENT = "#7fd6a8"      # Monika green
PINK = "#f2a1c4"
GREETING_OK = "[SMILE] Ciao, Giocatore! Eccomi, sono sul tuo desktop. Di cosa parliamo?"
GREETING_NOKEY = ("[CONCERNED] Ehm... non riesco ancora a pensare: mi servono le chiavi API. Aprimi il file .env nella cartella "
                  "del progetto e incolla GEMINI_API_KEY e/o ANTHROPIC_API_KEY, poi riavviami.")


class SpriteBank:
    """Expression -> pixmap with a safe fallback chain (tag -> SMILE -> any PNG -> painted placeholder)."""

    def __init__(self, folder: Path, height: int, outfit: str | None = None, accessories=()):
        self.root, self.height, self._cache, self._comp, self._ov = Path(folder), height, {}, {}, {}
        self.outfit, self.doki = outfit, None
        self.accessories = self._valid_acc(accessories)
        self.folder = self._resolve()

    # ---- accessories: separate overlays so they work with every outfit ---------------------------
    @property
    def layered(self) -> bool:
        """New-style sprites (hair left out, drawn as overlays); older flat installs already include the hair."""
        return self.folder != self.root and (self.root / "_acc" / "_hair_back.png").exists() and not (self.folder / "_flat").exists()

    def _valid_acc(self, names) -> tuple:
        from .sprite_recipe import ACCESSORIES
        return tuple(n for n in dict.fromkeys(names or ()) if n in ACCESSORIES and (self.root / "_acc" / f"{n}_back.png").exists())

    def set_accessories(self, names) -> tuple:
        self.accessories, self._comp = self._valid_acc(names), {}
        return self.accessories

    def set_doki(self, name: str | None) -> bool:
        """Show another Doki until set_doki(None): her real sprites (assets/sprites/doki_<name>, from scripts/import_ddlc.py)
        when installed, else Monika's sprite with recoloured hair."""
        from .dokis import DOKIS
        real = name is not None and (self.root / f"doki_{name}").is_dir()
        if name is not None and (name not in DOKIS or not (real or self.layered)):
            return False
        self.doki, self._comp, self._ov, self._cache = name, {}, {}, {}
        self.folder = self.root / f"doki_{name}" if real else self._resolve()
        return True

    def _overlay(self, name: str) -> QPixmap | None:
        if name not in self._ov:
            f = self.root / "_acc" / f"{name}.png"
            raw = QPixmap()
            if self.doki and name.startswith("_hair"):
                from .dokis import DOKIS, tint_png
                raw.loadFromData(tint_png(f, DOKIS[self.doki]))
            else:
                raw = QPixmap(str(f))
            self._ov[name] = None if raw.isNull() else raw.scaledToHeight(self.height, Qt.SmoothTransformation)
        return self._ov[name]

    def _compose(self, key: str, base: QPixmap) -> QPixmap:
        from .dokis import DOKIS
        from .sprite_recipe import BEHIND
        acc = self._valid_acc(DOKIS[self.doki].acc) if self.doki else self.accessories
        ck = (self.outfit, key, acc, self.doki)
        if ck not in self._comp:
            out = QPixmap(base.size())
            out.fill(Qt.transparent)
            p = QPainter(out)
            order = ([f"{a}_back" for a in acc] + ["_hair_back"]
                     + [f"{a}_front" for a in acc if a in BEHIND] + [None, "_hair_front"]
                     + [f"{a}_front" for a in acc if a not in BEHIND])
            for name in order:
                ov = base if name is None else self._overlay(name)
                if ov is not None:
                    p.drawPixmap(0, 0, ov)
            p.end()
            self._comp[ck] = out
        return self._comp[ck]

    def _resolve(self) -> Path:
        """assets/sprites/<outfit>/ when it exists, else the flat folder (older installs)."""
        sub = self.root / self.outfit if self.outfit else None
        return sub if sub is not None and sub.is_dir() else self.root

    def set_outfit(self, outfit: str) -> bool:
        if not (self.root / outfit).is_dir():
            return False
        self.outfit, self._cache, self._comp = outfit, {}, {}
        self.folder = self._resolve()
        return True

    def _load(self, key: str) -> QPixmap | None:
        if key in self._cache:
            return self._cache[key]
        pm = None
        f = self.folder / f"{key}.png"
        if f.exists():
            raw = QPixmap(str(f))
            if not raw.isNull():
                pm = raw.scaledToHeight(self.height, Qt.SmoothTransformation)
        self._cache[key] = pm
        return pm

    def get(self, tag: str, talking: bool = False) -> QPixmap:
        tag = normalize_tag(tag)
        for key in ([f"{tag}_talk"] if talking else []) + [tag, DEFAULT_EXPRESSION]:
            pm = self._load(key)
            if pm:
                return self._compose(key, pm) if self.layered else pm
        for f in sorted(self.folder.glob("*.png")) if self.folder.exists() else []:
            if not f.name.startswith("_"):
                pm = self._load(f.stem)
                if pm:
                    return self._compose(f.stem, pm) if self.layered else pm
        return self._placeholder()

    def _placeholder(self) -> QPixmap:
        pm = QPixmap(int(self.height * 0.74), self.height)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(60, 40, 70, 200))
        p.setPen(QColor(PINK))
        p.drawRoundedRect(pm.rect().adjusted(6, 6, -6, -6), 28, 28)
        p.setFont(QFont("Segoe UI", 11))
        p.drawText(pm.rect().adjusted(20, 20, -20, -20), Qt.AlignCenter | Qt.TextWordWrap,
                   "Sprite non trovati.\n\nEsegui:\npython scripts/download_sprites.py")
        p.end()
        return pm


class ModePill(QFrame):
    """Auto | Tranquilla | Intelligente"""
    changed = Signal(str)
    TIPS = {"auto": "Auto: scelgo io se bastano due chiacchiere (Gemini) o serve ragionare (Claude).",
            "calm": "Tranquilla: solo Gemini (gratis), per compagnia e risposte rapide.",
            "smart": "Intelligente: solo Claude, per codice, ragionamento, schermo e controllo del PC."}

    def __init__(self, mode: str):
        super().__init__()
        self.setObjectName("pill")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for m in MODES:
            b = QPushButton(MODE_LABELS[m])
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(self.TIPS[m])
            b.setObjectName("pillbtn")
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[m] = b
            b.clicked.connect(lambda _=False, mm=m: self.changed.emit(mm))
        self.set_mode(mode if mode in MODES else "auto")

    def set_mode(self, m: str) -> None:
        self.buttons[m].setChecked(True)

    def mode(self) -> str:
        return next(m for m, b in self.buttons.items() if b.isChecked())


class ConfirmBridge(QObject):
    """Lets the worker thread ask the user (modal box on the GUI thread) and block for the answer."""
    _ask = Signal(str, str, object)

    def __init__(self, parent_widget: QWidget):
        super().__init__(parent_widget)
        self.parent_widget = parent_widget
        self._ask.connect(self._show)
        self.pending: list[dict] = []

    def ask(self, tool: str, summary: str) -> str:
        box = {"event": threading.Event(), "result": "deny"}
        self.pending.append(box)
        self._ask.emit(tool, summary, box)
        box["event"].wait(300)
        self.pending.remove(box)
        return box["result"]

    def cancel_all(self) -> None:
        for b in list(self.pending):
            b["event"].set()   # result stays "deny"

    def _show(self, tool: str, summary: str, box) -> None:
        m = QMessageBox(self.parent_widget)
        m.setIcon(QMessageBox.Question)
        m.setWindowTitle("Monika chiede il permesso")
        m.setText("Posso farlo?")
        m.setInformativeText(summary[:900])
        once = m.addButton("Consenti", QMessageBox.AcceptRole)
        always = m.addButton("Consenti sempre (questa sessione)", QMessageBox.YesRole)
        m.addButton("Nega", QMessageBox.RejectRole)
        m.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        m.exec()
        c = m.clickedButton()
        box["result"] = "once" if c is once else "always" if c is always else "deny"
        box["event"].set()


class _Restart(QObject):
    go = Signal()


class _PhoneBridge(QObject):
    replied = Signal(object)   # a phone chat reply, handed from the server thread to the UI thread


class ChatWorker(QThread):
    done = Signal(object)
    failed = Signal(str)
    status = Signal(str)

    def __init__(self, assistant, text: str, mode: str):
        super().__init__()
        self.assistant, self.text, self.mode = assistant, text, mode

    def run(self) -> None:
        try:
            self.done.emit(self.assistant.respond(self.text, self.mode, status=self.status.emit))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class GlanceWorker(QThread):
    done = Signal(object)

    def __init__(self, assistant, mode: str):
        super().__init__()
        self.assistant, self.mode = assistant, mode

    def run(self) -> None:
        try:
            self.done.emit(self.assistant.glance(self.mode))
        except Exception:  # noqa: BLE001 - a failed glance (quota, network) must stay silent, not nag
            self.done.emit(None)


class SenseWorker(QThread):
    done = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        import pythoncom
        pythoncom.CoInitialize()   # audio devices are COM objects: every thread needs its own init
        try:
            self.done.emit(self.fn())
        except Exception:  # noqa: BLE001 - quota or network: she just stays quiet
            self.done.emit(None)
        finally:
            pythoncom.CoUninitialize()


class InitiativeWorker(QThread):
    done = Signal(object, str)

    def __init__(self, assistant, mode: str, kind: str, info: dict):
        super().__init__()
        self.assistant, self.mode, self.kind, self.info = assistant, mode, kind, info

    def run(self) -> None:
        try:
            self.done.emit(self.assistant.initiate(self.mode, self.kind, self.info), self.kind)
        except Exception:  # noqa: BLE001 - when she cannot speak first (quota, network) she simply stays quiet
            self.done.emit(None, self.kind)


class SpeechWorker(QThread):
    ready = Signal(int, object)   # token, path|None

    def __init__(self, speaker, text: str, token: int):
        super().__init__()
        self.speaker, self.text, self.token = speaker, text, token

    def run(self) -> None:
        self.ready.emit(self.token, self.speaker.speak(self.text))


STYLE = f"""
#bubble {{ background: rgba(24,20,34,228); border: 1px solid rgba(255,255,255,46); border-radius: 14px; }}
#name {{ color: {PINK}; font: 600 9pt 'Segoe UI'; }}
#text {{ background: transparent; border: none; color: #f6f0fa; font: 11pt 'Segoe UI'; }}
#status {{ color: rgba(246,240,250,150); font: italic 8pt 'Segoe UI'; }}
#bar {{ background: rgba(24,20,34,215); border: 1px solid rgba(255,255,255,40); border-radius: 16px; }}
QLineEdit {{ background: rgba(255,255,255,14); border: none; border-radius: 11px; padding: 5px 10px;
            color: #f6f0fa; font: 10pt 'Segoe UI'; selection-background-color: {ACCENT}; }}
#pill {{ background: rgba(255,255,255,16); border-radius: 12px; }}
#pillbtn {{ background: transparent; color: rgba(246,240,250,170); border: none; border-radius: 10px;
           padding: 3px 8px; font: 8pt 'Segoe UI'; }}
#pillbtn:checked {{ background: {ACCENT}; color: #14301f; font-weight: 600; }}
#pillbtn:hover:!checked {{ color: white; }}
QToolButton {{ background: transparent; color: #f6f0fa; border: none; font: 12pt 'Segoe UI Emoji'; padding: 2px 4px; }}
QToolButton:hover {{ background: rgba(255,255,255,24); border-radius: 8px; }}
"""


class StudyBoard(QWidget):
    """Study window: the topic map (the Markdown file, shown live) and a chalkboard for what needs writing out."""
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Studio con Monika")
        self.resize(520, 620)
        self.map = QTextBrowser()
        self.board = QTextEdit()
        self.board.setReadOnly(True)
        self.board.setStyleSheet("background:#1f3a2e; color:#f1f1e6; font-family:Consolas,monospace; font-size:15px; padding:8px;")
        self.board.setPlaceholderText("La lavagna è pulita: la userò quando serve.")
        self.tabs = QTabWidget()
        self.tabs.addTab(self.map, "Mappa")
        self.tabs.addTab(self.board, "Lavagna")
        done = QPushButton("Ho finito di studiare")
        done.clicked.connect(self.finished.emit)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)
        lay.addWidget(done)

    def set_map(self, md: str) -> None:
        self.map.setMarkdown(md)
        self.map.verticalScrollBar().setValue(self.map.verticalScrollBar().maximum())

    def set_board(self, text: str) -> None:
        self.board.setPlainText(text)
        self.tabs.setCurrentWidget(self.board)


class MonikaWindow(QWidget):
    def __init__(self, cfg: dict, assistant, speaker, root: Path, has_keys: bool = True):
        super().__init__()
        self.cfg, self.assistant, self.speaker, self.root = cfg, assistant, speaker, root
        ui = cfg["ui"]
        avail_h = QGuiApplication.primaryScreen().availableGeometry().height()
        self.sprite_h = min(ui["sprite_height"], max(260, avail_h - 130))   # small laptop screens: shrink to fit
        self.sprites = SpriteBank(root / "assets" / "sprites", self.sprite_h, ui.get("outfit"), ui.get("accessories", ()))
        self.tag, self.mouth_open, self.busy, self.muted = DEFAULT_EXPRESSION, False, False, bool(cfg.get("muted"))
        self._token, self._typed_token, self._drag = 0, -1, None
        self._workers: list[QThread] = []
        self._full, self._shown, self._t0 = "", 0, 0.0

        flags = Qt.FramelessWindowHint | Qt.Tool
        if ui.get("always_on_top", True):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Monika")

        # --- widgets
        self.sprite = QToolButton()   # a button gives us free, flat, click-through-able pixmap display
        self.sprite.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.sprite.setStyleSheet("background: transparent;")
        self.name = self._label("Monika", "name")
        self.text = QTextBrowser()
        self.text.setObjectName("text")
        self.text.setOpenExternalLinks(False)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.status = self._label("", "status")
        self.status.hide()
        self.bubble = QFrame()
        self.bubble.setObjectName("bubble")
        bl = QVBoxLayout(self.bubble)
        bl.setContentsMargins(12, 8, 12, 8)
        bl.setSpacing(2)
        for w in (self.name, self.text, self.status):
            bl.addWidget(w)
        self.offer_row = QFrame()
        orow = QHBoxLayout(self.offer_row)
        orow.setContentsMargins(0, 4, 0, 0)
        for label, yes in (("Sì, aiutami", True), ("No, grazie", False)):
            b = QPushButton(label)
            b.clicked.connect(lambda _c=False, y=yes: self._study_answer(y))
            orow.addWidget(b)
        self.offer_row.hide()
        bl.addWidget(self.offer_row)
        self.bubble.setFixedWidth(ui["bubble_width"])
        self.bubble.hide()

        self.input = QLineEdit()
        self.input.setPlaceholderText("Parla con me…")
        self.input.setMinimumWidth(110)
        self.input.returnPressed.connect(self.send)
        self.pill = ModePill(cfg.get("mode", "auto"))
        self.pill.changed.connect(self._mode_changed)
        self.mute = QToolButton()
        self.mute.setCursor(Qt.PointingHandCursor)
        self.mute.clicked.connect(self.toggle_mute)
        self.eye = QToolButton()          # "Sguardo": off at every start, on only by explicit choice (privacy)
        self.eye.setCheckable(True)
        self.eye.setCursor(Qt.PointingHandCursor)
        self.eye.setText("👁")
        self.eye.setToolTip("Sguardo: Monika tiene d'occhio lo schermo (spento)")
        self.eye.toggled.connect(self.toggle_watch)
        self.watch_timer = QTimer(self, interval=int(cfg.get("watch", {}).get("interval_s", 45)) * 1000,
                                  timeout=self._glance)
        self._glancing = False
        self.initiative = Initiative(cfg.get("initiative", {}))
        self._active_since, self._init_busy = time.time(), False
        self.init_timer = QTimer(self, interval=int(self.initiative.cfg["check_s"]) * 1000, timeout=self._initiative_tick)
        self.init_timer.start()
        self._slow = maintenance.Slowness()
        self.slow_timer = QTimer(self, interval=20_000, timeout=self._slow_tick)
        self.slow_timer.start()
        self._net_slow = maintenance.Slowness(ram=200, cpu=101, hits=3)   # fed with (delay in ms, 0)
        self.net_timer = QTimer(self, interval=60_000, timeout=self._net_tick)
        if cfg.get("network", {}).get("auto"):
            self.net_timer.start()
        if cfg.get("maintenance", {}).get("at_startup"):
            QTimer.singleShot(180_000, self._startup_maintenance)   # not while Windows is still booting
        self.detector = study.Detector(cfg.get("study"))
        self.study_timer = QTimer(self, interval=int(self.detector.cfg["check_s"]) * 1000, timeout=self._study_tick)
        self.study_timer.start()
        self.sense_cfg = {**senses.DEFAULTS, **cfg.get("senses", {})}
        self._sensing = False
        self.sense_timer = QTimer(self, singleShot=True, timeout=self._sense_tick)
        self._schedule_sense()
        self.idle_cfg = {"enabled": True, "min_s": 20, "max_s": 45, **cfg.get("idle_sprite", {})}
        self.idle_sprite_timer = QTimer(self, singleShot=True, timeout=self._idle_sprite_tick)
        self._schedule_idle_sprite()
        self.phone_bridge = _PhoneBridge(self)
        self.phone_bridge.replied.connect(lambda r: r.phone is not None and self._phone_go(r.phone))
        self.phone = phone.Phone(root, self._phone_say, cfg=cfg.get("phone"))
        self.assistant.phone_probe = lambda: (("here" if self.phone.here else "reachable")
                                              if self.phone.httpd and self.phone.connected() else None)
        self._phone_ask_at = 0.0
        if self.phone.cfg["enabled"]:
            self._phone_start()
        self.touch = Touch(cfg.get("touch", {}))
        self._typing_reaction, self._moods = False, []
        self._rest_tag, self._restore_at, self._press_at, self._hit, self._hit_key = DEFAULT_EXPRESSION, 0.0, None, None, None
        self.react_timer = QTimer(self, interval=250, timeout=self._react_tick)
        self.setMouseTracking(True)   # hover without a pressed button: she feels the cursor like a hand
        self.bar = QFrame()
        self.bar.setObjectName("bar")
        hb = QHBoxLayout(self.bar)
        hb.setContentsMargins(8, 5, 8, 5)
        hb.setSpacing(6)
        hb.addWidget(self.input, 1)
        hb.addWidget(self.pill)
        hb.addWidget(self.eye)
        hb.addWidget(self.mute)
        self.bar.setFixedWidth(ui["bubble_width"])

        # sprite on top; bubble + bar overlap its lower body (DDLC textbox style)
        self._base_h, self._study, self._offer, self._look, self._board = self.sprite_h, None, None, None, None
        self._fit_size()
        grid = QGridLayout(self)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.addWidget(self.sprite, 0, 0, Qt.AlignTop | Qt.AlignHCenter)
        bottom = QVBoxLayout()
        bottom.setSpacing(6)
        bottom.addStretch(1)
        bottom.addWidget(self.bubble, 0, Qt.AlignHCenter)
        bottom.addWidget(self.bar, 0, Qt.AlignHCenter)
        grid.addLayout(bottom, 0, 0)

        # --- audio, timers, tray, confirm
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(lambda _s: self._tick_mouth())
        self.type_timer = QTimer(self, interval=20, timeout=self._type_step)
        self.mouth_timer = QTimer(self, interval=150, timeout=self._tick_mouth)
        self.mouth_timer.start()
        self.confirm = ConfirmBridge(self)
        self._restart = _Restart(self)
        self._restart.go.connect(self.restart)
        if assistant.toolbox is not None:
            assistant.toolbox.confirm = self.confirm.ask
            assistant.toolbox.restart_cb = self._restart.go.emit
        self._build_tray()
        self._apply_mute_icon()
        self._set_sprite()
        self._place(ui.get("position"))
        self.speaker.preload(on_done=lambda s: None)
        self._doki = None
        name = dokis.pick(cfg.get("doki_event"))
        if name and self.sprites.set_doki(name):
            self._doki = name
            QTimer.singleShot(1200, self._doki_start)
        else:
            self.say((GREETING_OK.replace("Giocatore", self._player_name()) if has_keys else GREETING_NOKEY), speak=has_keys)

    # ---- helpers ---------------------------------------------------------------------------------
    @staticmethod
    def _label(text: str, name: str):
        from PySide6.QtWidgets import QLabel
        lb = QLabel(text)
        lb.setObjectName(name)
        lb.setWordWrap(True)
        return lb

    def _place(self, pos) -> None:
        if pos and len(pos) == 2:
            # A saved position can point off-screen (monitor unplugged, display scale changed): she has no
            # taskbar button, so she would be lost. Keep her on a screen, else use the default corner.
            x, y = int(pos[0]), int(pos[1])
            for s in QGuiApplication.screens():
                g = s.availableGeometry()
                if g.intersects(QRect(x, y, self.width(), self.height())):
                    self.move(max(g.left(), min(x, g.right() - self.width())),
                              max(g.top(), min(y, g.bottom() - self.height())))
                    return
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 24, scr.bottom() - self.height() - 8)

    def _fit_size(self) -> None:
        self.setFixedWidth(max(self.sprites.get("SMILE").width(), self.cfg["ui"]["bubble_width"]) + 16)
        self.setFixedHeight(self.sprite_h + 8 + 8 + 46)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(self.sprites.get("SMILE").scaledToHeight(64, Qt.SmoothTransformation)), self)
        menu = QMenu()
        menu.addAction("Mostra / nascondi", self._toggle_visible)
        menu.addAction("Riporta Monika qui dal telefono", lambda: self._phone_go(False))
        menu.addAction("Esci", QApplication.instance().quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._toggle_visible() if r == QSystemTrayIcon.Trigger else None)
        self.tray.setToolTip("Monika (amministratore)" if sysinfo.is_admin() else "Monika")
        self.tray.show()

    def _toggle_visible(self) -> None:
        self.setVisible(not self.isVisible())
        if self.isVisible():
            self.raise_()

    # ---- sprite & mouth --------------------------------------------------------------------------
    def _set_sprite(self) -> None:
        pm = self.sprites.get(self.tag, self.mouth_open)
        self.sprite.setIcon(QIcon(pm))
        self.sprite.setIconSize(pm.size())
        self.sprite.setFixedSize(pm.size())

    def set_expression(self, tag: str) -> None:
        self.tag = self._rest_tag = normalize_tag(tag)
        self._set_sprite()

    def _speaking(self) -> bool:
        return self.type_timer.isActive() or self.player.playbackState() == QMediaPlayer.PlayingState

    def _tick_mouth(self) -> None:
        want = (not self.mouth_open) if self._speaking() else False
        if want != self.mouth_open:
            self.mouth_open = want
            self._set_sprite()

    # ---- text ------------------------------------------------------------------------------------
    def say(self, raw: str, speak: bool = True) -> None:
        self.show_reply(parse_reply(raw), speak=speak)

    def show_reply(self, reply: Reply, speak: bool = True) -> None:
        self._typing_reaction = False
        self._study_apply(reply)
        if reply.outfit:
            self.set_outfit(reply.outfit)
        if reply.accessories is not None:
            self.set_accessories(reply.accessories)
        self.set_expression(reply.tag)
        self._moods = list(reply.moods)
        if reply.sense and self.sense_cfg["enabled"] and not self._sensing:
            self._sense(reply.sense, asked=True)
        if reply.code_blocks:
            QApplication.clipboard().setText(max((c for _l, c in reply.code_blocks), key=len))
        self._token += 1
        token = self._token
        self.player.stop()
        text = reply.text or "…"
        if speak and not self.muted:
            w = SpeechWorker(self.speaker, reply.raw or reply.text, token)
            w.ready.connect(lambda t, p, txt=text: self._speech_ready(t, p, txt))
            self._keep(w)
            w.start()
            QTimer.singleShot(2500, lambda t=token, txt=text: self._start_typing(t, txt))   # don't wait forever on slow TTS
        else:
            self._start_typing(token, text)

    def _speech_ready(self, token: int, path, text: str) -> None:
        if token != self._token:
            return
        if path:
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.audio.setVolume(1.0)
            self.player.play()
        self._start_typing(token, text)

    def _start_typing(self, token: int, text: str) -> None:
        if token != self._token or token == self._typed_token:   # stale reply, or already typed (audio + 2.5 s timeout race)
            return
        self._typed_token = token
        self._full, self._shown, self._t0 = text, 0, time.monotonic()
        self.status.hide()
        self.bubble.show()
        self.text.setPlainText("")
        self.type_timer.start()

    def _type_step(self) -> None:
        n = min(len(self._full), int((time.monotonic() - self._t0) * self.cfg["ui"]["typewriter_cps"]))
        if n != self._shown:
            self._shown = n
            self.text.setPlainText(self._full[:n])
            while self._moods and n >= self._moods[0][0] * len(self._full):
                self.set_expression(self._moods.pop(0)[1])
            self._fit()
        if n >= len(self._full):
            self.type_timer.stop()
            if not self._doki:   # the Doki event keeps the input locked until it is over
                self.set_busy(False)

    def _fit(self) -> None:
        h = int(self.text.document().size().height()) + 6
        self.text.setFixedHeight(max(24, min(h, 170)))
        self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())

    # ---- chat ------------------------------------------------------------------------------------
    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.input.setEnabled(not busy)
        if not busy:
            self.input.setFocus()

    def send(self) -> None:
        text = self.input.text().strip()
        if not text or self.busy:
            return
        self.input.clear()
        self._study_hide_offer(declined=True)
        if net := network.wanted(text):   # before the RAM words: "internet lento sul pc" is about the network
            return self._network_restore() if net == "restore" else self._network()
        if app := maintenance.keep_open(text):
            maintenance.remember_no(self._mfolder(), apps=[app])
            return self.say(f"[SMILE] Va bene, {app} non lo chiudo più.")
        if maintenance.wants_plans(text):
            return self._show_plans()
        if maintenance.wants_ram(text):
            return self._ram_clean()
        if maintenance.wanted(text):
            return self._maintenance()
        if go := pdfout.intent(text):   # handled here, not by the model: it used to promise the file without sending it
            if not self._study:
                self._study_start(study.FREE_TOPIC, ask=False)
            return self._pdf(*go)
        self._ask(text)

    def _ask(self, text: str) -> None:
        self.set_busy(True)
        self._typing_reaction = False
        self.set_expression("THINKING")
        self.player.stop()
        self._token += 1
        self.type_timer.stop()
        self.text.setPlainText("…")
        self.status.setText("")
        self.bubble.show()
        w = ChatWorker(self.assistant, text, self.pill.mode())
        w.done.connect(self._on_reply)
        w.failed.connect(self._on_error)
        w.status.connect(lambda s: (self.status.setText(f"⚙ {s}"), self.status.show()))
        self._keep(w)
        w.start()

    def _on_reply(self, reply: Reply) -> None:
        self.status.hide()
        self.input.setToolTip(f"Ultima risposta: {reply.engine}" + (f" · {reply.notice}" if reply.notice else ""))
        self.show_reply(reply)

    def _on_error(self, msg: str) -> None:
        self.status.hide()
        self.set_expression("CONCERNED")
        self.text.setPlainText(f"Ahi, qualcosa non ha funzionato: {msg[:300]}")
        self._fit()
        self.set_busy(False)

    # ---- PC maintenance --------------------------------------------------------------------------
    def _judge(self, claude, name: str, files: list, apps: list, startup: list) -> dict:
        return maintenance.judge(lambda prompt: claude.chat("Rispondi solo con il JSON richiesto.", [], prompt, toolbox=None),
                                 name, files, apps, startup)

    def _mfolder(self) -> Path:
        return self.root / "data" / "vault" / "Manutenzione"

    def _claude(self):
        return getattr(getattr(self.assistant, "router", None), "claude", None)

    def _stamp(self) -> Path:
        return self._mfolder() / "ultimo-controllo.txt"

    def _startup_maintenance(self) -> None:
        """Once a day, silent unless there is something to say."""
        stamp = self._stamp()
        if not (stamp.exists() and stamp.read_text(encoding="utf-8") == f"{datetime.now():%Y-%m-%d}"):
            self._maintenance(quiet=True)

    def _close_unneeded(self, claude, name: str, folder: Path) -> tuple[list[str], list[str]]:
        """Worker thread. Apps are judged apart from files: a file's content must never decide what gets closed."""
        apps = maintenance.allowed(maintenance.background_apps(), maintenance.load_no(folder))
        return maintenance.close_apps(self._judge(claude, name, [], apps, [])["close"])

    def _maintenance(self, quiet: bool = False) -> None:
        claude = self._claude()
        if claude is None:
            if not quiet:
                self.say("[CONCERNED] Per la manutenzione mi serve la mente di Claude: collegalo e riprova.", speak=False)
            return
        if getattr(self, "_cleaning", False):
            return
        self._cleaning = True
        name, folder = self._player_name(), self._mfolder()
        if not quiet:
            self.say("[SERIOUS] Controllo il PC file per file. Ci metto qualche minuto: chiudo le app che non servono, "
                     "per file e avvio aspetto il tuo sì.")

        def job():
            try:
                no = maintenance.load_no(folder)
                roots = [p for p in (Path.home() / d for d in maintenance.FOLDERS) if p.is_dir()]
                startup = [s for s in maintenance.startup_entries() if s["name"] not in no["startup"]]
                plan = self._judge(claude, name, maintenance.scan_files(roots, skip=no["files"]), [], startup)
                plan["closed"], plan["busy"] = self._close_unneeded(claude, name, folder)
                return plan
            except Exception as e:  # noqa: BLE001 - say why instead of dying silently
                return str(e)
        w = SenseWorker(job)
        w.done.connect(lambda plan: self._maintenance_plan(plan, quiet))
        self._keep(w)
        w.start()

    def _closed_text(self, closed: list[str]) -> str:
        return f" Ho chiuso: {', '.join(closed)}. Se una ti serve, scrivimi \"non chiudere\" e il suo nome." if closed else ""

    def _maintenance_plan(self, plan, quiet: bool = False) -> None:
        if not isinstance(plan, dict):
            self._cleaning = False
            if not quiet:
                self.say(f"[SAD] Non sono riuscita a finire il controllo. ({str(plan)[:120]})", speak=False)
            return
        self._stamp().parent.mkdir(parents=True, exist_ok=True)
        self._stamp().write_text(f"{datetime.now():%Y-%m-%d}", encoding="utf-8")
        closed = plan.get("closed", [])
        if closed:
            maintenance.log(self._mfolder(), f"## {datetime.now():%Y-%m-%d %H:%M} - app chiuse\n{', '.join(closed)}")
        if not (plan["delete"] or plan["disable"]):
            self._cleaning = False
            if closed or not quiet:
                self.say("[CONTENT] Ho controllato: niente file o voci di avvio da togliere." + self._closed_text(closed))
            return
        self._show_plan(plan, quiet)
        self.say("[SMILE] " + (plan.get("note") or "Ecco cosa toglierei.") + " Togli la spunta a ciò che vuoi tenere."
                 + self._closed_text(closed), speak=not closed)

    def _show_plan(self, plan: dict, quiet: bool) -> None:
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem, QVBoxLayout
        folder = self._mfolder()
        maintenance.log(folder, f"## {datetime.now():%Y-%m-%d %H:%M} - piano proposto\n{maintenance.describe(plan)}")
        d = self._plan_dialog = QDialog()
        d.setWindowTitle("Manutenzione di Monika: cosa faccio?")
        d.resize(820, 560)
        box = d.box = QListWidget()
        rows = [("delete", f, f"Cestino: {f['path']}  ({f['size'] / (1 << 20):.1f} MB, {f['why']})") for f in plan["delete"]]
        rows += [("disable", s, f"Togliere dall'avvio: {s['name']}") for s in plan["disable"]]
        for _, _, label in rows:
            item = QListWidgetItem(label, box)
            item.setCheckState(Qt.Checked)
        buttons = QDialogButtonBox()
        yes = d.yes = buttons.addButton("Fai quelle spuntate", QDialogButtonBox.ActionRole)
        never = d.never = buttons.addButton("No a tutto (ricordalo)", QDialogButtonBox.ActionRole)
        buttons.addButton("Non ora", QDialogButtonBox.RejectRole).setDefault(True)
        lay = QVBoxLayout(d)
        lay.addWidget(box)
        lay.addWidget(buttons)

        def refuse(refused):
            maintenance.remember_no(folder, files=[x["path"] for k, x in refused if k == "delete"],
                                    startup=[x["name"] for k, x in refused if k == "disable"])

        def decide(all_no: bool):
            picked = [not all_no and box.item(i).checkState() == Qt.Checked for i in range(box.count())]
            refused = [(k, x) for (k, x, _), ok in zip(rows, picked) if not ok]
            refuse(refused)
            go = {"delete": [], "disable": [], "close": []}
            for (k, x, _), ok in zip(rows, picked):
                if ok:
                    go[k].append(x)
            maintenance.log(folder, f"Risposta: {sum(picked)} accettate, {len(refused)} rifiutate (non le ripropongo).")
            d.accept()
            if any(picked):
                return self._maintenance_run(go)
            self._cleaning = False
            self.say("[SMILE] Va bene, non tocco niente e me lo ricordo.")

        def later():
            self._cleaning = False
            maintenance.log(folder, "Risposta: non ora.")
        yes.clicked.connect(lambda: decide(False))
        never.clicked.connect(lambda: decide(True))
        buttons.rejected.connect(d.reject)
        d.rejected.connect(later)
        if quiet:   # she started it: never steal the keyboard from a game or a document
            d.setAttribute(Qt.WA_ShowWithoutActivating)
        else:
            d.setWindowFlag(Qt.WindowStaysOnTopHint)
        d.show()

    def _show_plans(self) -> None:
        from PySide6.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout
        f = self._mfolder() / "piani.md"
        if not f.exists():
            return self.say("[SMILE] Non ti ho ancora proposto nessun piano.", speak=False)
        d = self._plans_dialog = QDialog()
        d.setWindowTitle("I piani proposti da Monika")
        d.resize(820, 560)
        box = d.box = QPlainTextEdit(f.read_text(encoding="utf-8"))
        box.setReadOnly(True)
        box.moveCursor(box.textCursor().MoveOperation.End)   # newest at the bottom
        QVBoxLayout(d).addWidget(box)
        d.show()

    # ---- RAM ---------------------------------------------------------------------------------------
    def _slow_tick(self) -> None:
        import psutil
        if reason := self._slow.feed(psutil.virtual_memory().percent, psutil.cpu_percent()):
            self._ram_clean(reason)

    def _ram_clean(self, reason: str = "") -> None:
        """Free idle memory and close the background apps nobody needs now."""
        if getattr(self, "_cleaning", False):
            return
        self._cleaning = True
        claude, name, folder = self._claude(), self._player_name(), self._mfolder()
        self.say(f"[CONCERNED] Il PC fatica ({reason}): faccio un po' di spazio." if reason else "[SERIOUS] Faccio subito un po' di spazio.",
                 speak=False)

        def job():
            freed, closed = maintenance.trim_ram(), []
            try:
                if claude:
                    closed = self._close_unneeded(claude, name, folder)[0]
            except Exception:  # noqa: BLE001 - the memory is freed anyway
                pass
            return freed, closed

        def done(res):
            self._cleaning = False
            if res is None:
                return self.say("[SAD] Non sono riuscita a liberare la memoria.", speak=False)
            freed, closed = res
            if closed:
                maintenance.log(folder, f"## {datetime.now():%Y-%m-%d %H:%M} - app chiuse\n{', '.join(closed)}")
            self.say(f"[CONTENT] Ho liberato {freed} MB di memoria." + self._closed_text(closed), speak=False)
        w = SenseWorker(job)
        w.done.connect(done)
        self._keep(w)
        w.start()

    def _maintenance_run(self, plan: dict) -> None:
        folder = self._mfolder()
        w = SenseWorker(lambda: maintenance.apply(plan, folder / "backup"))

        def done(report):
            self._cleaning = False
            if report is None:
                return self.say("[SAD] Qualcosa è andato storto durante la pulizia.", speak=False)
            maintenance.log(folder, "Fatto:\n" + report)
            tail = " I file sono nel Cestino, se ti serve qualcosa lo riprendi da lì." if plan["delete"] else ""
            self.say(f"[CONTENT] Fatto!{tail} Il resoconto è nei piani.")
        w.done.connect(done)
        self._keep(w)
        w.start()

    # ---- network -----------------------------------------------------------------------------------
    def _net_folder(self) -> Path:
        return self.root / "data" / "vault" / "Rete"

    def _run_job(self, fn, done) -> None:
        w = SenseWorker(fn)
        w.done.connect(done)
        self._keep(w)
        w.start()

    def _net_tick(self) -> None:
        def done(ms):
            if self._net_slow.feed(9999 if ms is None else ms, 0):
                self._network(auto=True)
        self._run_job(lambda: network.ping_ms() or 9999, done)

    def _network(self, auto: bool = False) -> None:
        """Manual: full scan, report, and the DNS change on a yes. Automatic: light scan and safe fixes only."""
        if getattr(self, "_netting", False):
            return
        self._netting = True
        backup = self._net_folder() / "dns-prima.json"
        self.say("[CONCERNED] La rete arranca: controllo." if auto else "[SERIOUS] Scansiono la rete, un momento.", speak=False)

        def job():
            report = network.scan(full=not auto)
            network.flush()
            better, changed = network.best(report), False
            if auto and better and sysinfo.is_admin():   # as administrator no permission window appears
                changed = network.set_dns(report["link"]["index"], network.DNS[better[0]], backup)
            return report, better, changed

        def done(res):
            self._netting = False
            if res is None:
                return self.say("[SAD] Non sono riuscita a controllare la rete.", speak=False)
            report, better, changed = res
            text = network.describe(report)
            folder = self._net_folder()
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / "rapporti.md").open("a", encoding="utf-8") as f:
                f.write(f"## {datetime.now():%Y-%m-%d %H:%M} - {'automatica' if auto else 'richiesta'}\n{text}\n\n")
            if auto:
                tip = (f" Ho messo il DNS di {better[0]}." if changed else
                       f" Con il DNS di {better[0]} andrebbe meglio: scrivimi \"velocizza la rete\"." if better else "")
                busy = f" Sta usando la linea: {', '.join(report['hogs'])}." if report["used"] > 2 and report["hogs"] else ""
                return self.say("[CONCERNED] Ho svuotato la cache DNS." + busy + tip, speak=False)
            self._network_report(text, report, better, backup)
        self._run_job(job, done)

    def _network_report(self, text: str, report: dict, better, backup: Path) -> None:
        from PySide6.QtWidgets import QMessageBox
        box = self._net_box = QMessageBox()
        box.setWindowTitle("La rete, secondo Monika")
        box.setWindowModality(Qt.NonModal)
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        ask = (f"\n\nIl DNS di {better[0]} risponde in {better[1]:.0f} ms: le pagine si aprirebbero prima. Lo imposto? "
               "Windows chiederà il permesso, e posso sempre rimettere quello di prima.") if better else \
              "\n\nHo svuotato la cache DNS. Il resto dipende dalla linea: da qui non si può fare di più."
        box.setText(text + ask)
        if better:
            box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            box.setDefaultButton(QMessageBox.No)
            box.button(QMessageBox.Yes).clicked.connect(lambda: self._network_dns(report["link"]["index"], better[0], backup))
        box.open()
        self.say("[SMILE] Ecco il controllo della rete.", speak=False)

    def _network_dns(self, index: int, name: str, backup: Path) -> None:
        def done(ok):
            self.say(f"[CONTENT] Fatto, ora usi il DNS di {name}. Per tornare indietro scrivimi \"ripristina la rete\"." if ok
                     else "[SAD] Il DNS non è cambiato: forse hai annullato la richiesta di Windows.", speak=False)
        self._run_job(lambda: network.set_dns(index, network.DNS[name], backup), done)

    def _network_restore(self) -> None:
        backup = self._net_folder() / "dns-prima.json"
        if not backup.exists():
            return self.say("[SMILE] Non ho cambiato niente nella rete: non c'è nulla da ripristinare.", speak=False)
        self._run_job(lambda: network.restore(backup), lambda ok: self.say(
            "[CONTENT] Ho rimesso il DNS di prima." if ok else "[SAD] Non sono riuscita a ripristinarlo.", speak=False))

    def _set_network_auto(self, on: bool) -> None:
        self.cfg.setdefault("network", {})["auto"] = on
        save_user_setting(["network", "auto"], on, self.root)
        self.net_timer.start() if on else self.net_timer.stop()

    def _keep(self, w: QThread) -> None:
        self._workers = [x for x in self._workers if x.isRunning()] + [w]

    # ---- controls --------------------------------------------------------------------------------
    def _mode_changed(self, m: str) -> None:
        self.cfg["mode"] = m
        save_user_setting(["mode"], m, self.root)

    def toggle_watch(self, on: bool) -> None:
        self.eye.setToolTip("Sguardo: Monika tiene d'occhio lo schermo (ACCESO)" if on
                            else "Sguardo: Monika tiene d'occhio lo schermo (spento)")
        self.eye.setStyleSheet("background: rgba(231,111,167,150); border-radius: 8px;" if on else "")
        if on:
            self.watch_timer.start()
            self.say("[SMILE] Ok, do un'occhiata allo schermo ogni tanto e ti dico qualcosa solo se serve. "
                     "Spegni l'occhio quando vuoi.", speak=False)
        else:
            self.watch_timer.stop()

    def _glance(self) -> None:
        if self.busy or self._glancing or not self.isVisible():
            return
        self._glancing = True
        w = GlanceWorker(self.assistant, self.pill.mode())
        w.done.connect(self._on_glance)
        self._keep(w)
        w.start()

    def _on_glance(self, reply) -> None:
        self._glancing = False
        if reply is not None and self.eye.isChecked() and not self.busy:
            self.show_reply(reply)

    # ---- she never stays frozen on one sprite ---------------------------------------------------
    def _schedule_idle_sprite(self) -> None:
        if self.idle_cfg["enabled"]:
            self.idle_sprite_timer.start(int(random.uniform(self.idle_cfg["min_s"], self.idle_cfg["max_s"]) * 1000))

    def _free(self) -> bool:
        return not (self.busy or self._study or self._offer or self._doki or self._speaking()) and self.isVisible()

    def _idle_sprite_tick(self) -> None:
        self._schedule_idle_sprite()
        if not self._free():
            return
        from .sprite_recipe import LOCAL_OUTFITS
        own = self.cfg.get("ui", {}).get("outfit", "def")   # the outfit she chose: never overwritten by these changes
        poses = [o for o in dict.fromkeys((own, *LOCAL_OUTFITS)) if (self.sprites.root / o).is_dir()]
        if len(poses) > 1 and random.random() < 0.6:
            self.sprites.set_outfit(random.choice([o for o in poses if o != self.sprites.outfit]))
        self.set_expression(random.choice([t for t in ("SMILE", "CONTENT", "TEASING", "THINKING", "SHY", "EXCITED") if t != self.tag]))

    # ---- phone ----------------------------------------------------------------------------------
    def _phone_start(self) -> None:
        try:
            self.phone.start()
        except OSError as e:   # port busy
            self.phone.cfg["enabled"] = False
            self.say(f"[CONCERNED] Non riesco ad aprire la porta per il telefono ({e.strerror or e}).", speak=False)

    def _phone_say(self, text: str) -> dict:
        """Server thread: a chat line typed on the phone. Gemini only, no PC tools."""
        r = self.assistant.respond(text, "calm", phone=True)
        audio = None if self.muted else self.speaker.speak(r.raw or r.text)
        self.phone_bridge.replied.emit(r)
        return {"tag": r.tag, "text": r.text, "audio": audio}

    def _phone_tick(self, idle: float) -> None:
        if not (self.phone.httpd and self.phone.connected()):
            return
        if self.phone.here and idle < 45:
            self._phone_go(False)      # the Giocatore is back at the PC: so is she
        elif (not self.phone.here and idle >= 600 and not self._doki and not self._study
              and time.time() - self._phone_ask_at > 3600):
            self._phone_ask_at = time.time()
            w = SenseWorker(lambda: self.assistant.wants_phone(int(idle // 60)))
            w.done.connect(lambda yes: yes and self._phone_go(True))
            self._keep(w)
            w.start()

    def _phone_go(self, on: bool) -> None:
        if on == self.phone.here or (on and not self.phone.connected()):
            return
        self.phone.here = on
        if on:
            self.phone.push("EXCITED", "Eccomi! Mi sono spostata sul tuo telefono.")
            self._when_quiet(self.hide)
        else:
            self.phone.push("SMILE", "Torno sul PC. Se mi scrivi da qui ti rispondo comunque.")
            self.show()
            self.raise_()
            self.say("[SMILE] Eccomi di nuovo qui sul PC!")

    def _when_quiet(self, fn) -> None:
        """Run fn once she has finished speaking (a moment after, so the last words can be read)."""
        if self._speaking() or self.busy:
            QTimer.singleShot(500, lambda: self._when_quiet(fn))
        else:
            QTimer.singleShot(1500, fn)

    def _set_phone(self, on: bool) -> None:
        self.phone.cfg["enabled"] = on
        save_user_setting(["phone", "enabled"], on, self.root)
        if on:
            self._phone_start()
            self._phone_qr()
        else:
            self.phone.stop()
            self.show()

    def _phone_qr(self) -> None:
        import io

        import segno
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        if not self.phone.httpd:
            return
        buf = io.BytesIO()
        segno.make(self.phone.url()).save(buf, kind="png", scale=6, border=4)   # scanners need a wide light margin
        pm = QPixmap()
        pm.loadFromData(buf.getvalue())
        if getattr(self, "_qr_dialog", None):
            self._qr_dialog.close()
        d = self._qr_dialog = QDialog(self)   # NOT modal: a modal box left open froze her
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.setWindowTitle("Monika sul telefono")
        lay = QVBoxLayout(d)
        qr = self._label("", "qr")
        qr.setPixmap(pm)
        lay.addWidget(qr)
        others = [a for a in phone.addresses() if a != phone.lan_ip()]
        url = self._label("\n".join([self.phone.url()] + [self.phone.url(a) for a in others]), "url")
        url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(url)
        lay.addWidget(self._label("Inquadra il codice col telefono (stessa rete Wi-Fi del PC) o scrivi l'indirizzo. Chi ha questo "
                                  "indirizzo può chiacchierare con lei, ma non può usare il PC. La prima volta Windows può "
                                  "chiedere di consentire l'accesso alla rete: scegli 'Reti private'. Se il QR non si apre, prova gli altri "
                                  "indirizzi sotto, oppure scrivili a mano nel browser del telefono.", "note"))
        d.show()

    # ---- senses ---------------------------------------------------------------------------------
    def _schedule_sense(self) -> None:
        if self.sense_cfg["enabled"]:
            self.sense_timer.start(int(random.uniform(self.sense_cfg["min_min"], self.sense_cfg["max_min"]) * 60_000))

    def _sense_tick(self) -> None:
        self._schedule_sense()
        if self._sensing or not self._free() or sysinfo.foreground_is_fullscreen():
            return
        w = SenseWorker(self.assistant.wants_to_sense)
        w.done.connect(lambda kinds: kinds and self.sense_cfg["enabled"] and self._free() and self._sense(kinds, asked=False))
        self._keep(w)
        w.start()

    def _sense(self, kinds: list, asked: bool) -> None:
        self._sensing = True
        QTimer.singleShot(500, lambda: self._sense_when_quiet(list(kinds), asked))

    def _sense_when_quiet(self, kinds: list, asked: bool) -> None:
        if self._speaking() or self.busy:   # don't record her own voice
            QTimer.singleShot(500, lambda: self._sense_when_quiet(kinds, asked))
            return
        icons = {"schermi": "🖥 schermi", "audio_pc": "🔊 audio del PC", "microfono": "🎙 microfono", "webcam": "📷 webcam"}
        self.status.setText("Sto percependo: " + ", ".join(icons[k] for k in kinds))   # always visible while she senses
        self.status.show()
        self.bubble.show()
        if "webcam" in kinds:
            senses.webcam_shot(self, lambda jpeg: self._sense_run(kinds, jpeg, asked))
        else:
            self._sense_run(kinds, None, asked)

    def _sense_run(self, kinds: list, jpeg, asked: bool) -> None:
        w = SenseWorker(lambda: self.assistant.perceive(kinds, jpeg, asked))
        w.done.connect(self._on_sensed)
        self._keep(w)
        w.start()

    def _on_sensed(self, reply) -> None:
        self.status.hide()
        if reply is not None and not self.busy and not self._doki:
            self.show_reply(reply)
        self._sensing = False

    def _set_senses(self, on: bool) -> None:
        self.sense_cfg["enabled"] = on
        self.cfg.setdefault("senses", {})["enabled"] = on
        save_user_setting(["senses", "enabled"], on, self.root)
        self.sense_timer.stop()
        self._schedule_sense()

    def set_outfit(self, name: str) -> None:
        if name and name != self.sprites.outfit and self.sprites.set_outfit(name):
            save_user_setting(["ui", "outfit"], name, self.root)
            self._set_sprite()

    # ---- the mouse as a hand --------------------------------------------------------------------
    def _sprite_pos(self, pos):
        """Window position -> (x, y, w, h) inside her sprite, or None if the cursor is not on her body (transparent = nothing)."""
        r = self.sprite.geometry()
        x, y = int(pos.x()) - r.x(), int(pos.y()) - r.y()
        if not (0 <= x < r.width() and 0 <= y < r.height()):
            return None
        pm = self.sprites.get(self.tag, self.mouth_open)
        if self._hit_key != pm.cacheKey():
            self._hit, self._hit_key = pm.toImage(), pm.cacheKey()
        return (x, y, r.width(), r.height()) if self._hit.pixelColor(x, y).alpha() > 40 else None

    def _player_name(self) -> str:
        return (getattr(self.assistant.memory, "player_name", lambda: None)() or "Giocatore")

    def _touchable(self) -> bool:
        talking = self.player.playbackState() == QMediaPlayer.PlayingState or (self.type_timer.isActive() and not self._typing_reaction)
        return self.touch.enabled and self.isVisible() and not self.busy and not talking

    def _on_hover(self, pos) -> None:
        if not self._touchable():
            return
        hit = self._sprite_pos(pos)
        now = time.monotonic()
        if hit is None:
            r = self.touch.leave(now)
        else:
            r = self.touch.move(*hit, now)
            if self.touch.stage:
                self._restore_at = max(self._restore_at, time.time() + 1.2)   # keep the pose while she is being stroked
        if r:
            self._react(r)

    def _react(self, r) -> None:
        self.tag = normalize_tag(r.tag)
        self._set_sprite()
        self._restore_at = time.time() + r.hold_s
        if r.event:
            self.assistant.note_event(r.event) if hasattr(self.assistant, "note_event") else None
        if r.line and self._touchable():
            self._token += 1
            self._typing_reaction = True
            self._start_typing(self._token, r.line.replace("Giocatore", self._player_name()))
        self.react_timer.start()

    def _react_tick(self) -> None:
        r = self.touch.tick(time.monotonic())
        if r:
            self._react(r)
        elif self.touch.stage == 0 and time.time() >= self._restore_at:
            self.react_timer.stop()
            if self.tag != self._rest_tag and not self.busy:
                self.tag = self._rest_tag
                self._set_sprite()

    def set_accessories(self, names) -> None:
        names = list(self.sprites.set_accessories(names))
        if names != list(self.cfg["ui"].get("accessories", [])):
            self.cfg["ui"]["accessories"] = names
            save_user_setting(["ui", "accessories"], names, self.root)
        self._set_sprite()

    # ---- random start-up event: another Doki appears and Monika 'deletes' her -----------------------
    def _doki_say(self, raw: str, nxt, delay: int) -> None:
        self.say(raw.replace("{n}", self._player_name()))
        self._doki_wait(nxt, delay)

    def _doki_wait(self, nxt, delay: int) -> None:
        if self._typed_token != self._token or self._speaking():
            QTimer.singleShot(300, lambda: self._doki_wait(nxt, delay))
        else:
            QTimer.singleShot(delay, nxt)

    def _doki_start(self) -> None:
        d = dokis.DOKIS[self._doki]
        self.set_busy(True)
        self.name.setText(d.label)
        self._set_sprite()
        self._doki_say(d.greet, lambda: self._doki_say(d.cut, self._doki_glitch, 400), 900)

    def _blank(self) -> None:
        pm = QPixmap(self.sprite.iconSize())
        pm.fill(Qt.transparent)
        self.sprite.setIcon(QIcon(pm))

    def _doki_glitch(self, n: int = 0) -> None:
        self.player.stop()
        if n < 10:
            self._blank() if n % 2 == 0 else self._set_sprite()
            QTimer.singleShot(70, lambda: self._doki_glitch(n + 1))
        else:
            self._blank()
            self.bubble.hide()
            QTimer.singleShot(1600, self._doki_end)

    def _doki_end(self) -> None:
        gone, self._doki = self._doki, None
        self.sprites.set_doki(None)
        self.name.setText("Monika")
        self.cfg.setdefault("doki", {})["last"] = gone
        save_user_setting(["doki", "last"], gone, self.root)   # she remembers, and plays dumb when asked
        self.set_busy(False)
        self.set_expression("SMILE")
        self.say(random.choice(dokis.APOLOGIES).replace("{n}", self._player_name()))

    # ---- study mode: she notices you are studying, offers help, then teaches with a map and a board ---
    def _study_tick(self) -> None:
        if self.busy or self._init_busy or self._study or self._offer or self._doki or not self.isVisible():
            return
        if topic := self.detector.feed(sysinfo.foreground_title()):
            self._study_offer(topic)

    def _teacher(self, on: bool) -> None:
        if on:
            self._look = (self.sprites.outfit, self.sprites.accessories)
            self.sprites.set_outfit(study.TEACHER_OUTFIT)
            self.sprites.set_accessories(study.TEACHER_ACC)
        elif self._look:
            self.sprites.set_outfit(self._look[0] or "def")
            self.sprites.set_accessories(self._look[1])
            self._look = None
        self._set_sprite()

    def _study_offer(self, topic: str) -> None:
        self._offer = topic
        self._teacher(True)
        what = f" («{topic}»)" if topic else ""
        self.say(study.OFFER.replace("{what}", what).replace("{n}", self._player_name()))
        self.offer_row.show()

    def _study_hide_offer(self, declined: bool = False) -> None:
        if self._offer is None:
            return
        self._offer = None
        self.offer_row.hide()
        if declined:
            self.detector.declined()
        if not self._study:
            self._teacher(False)

    def _study_answer(self, yes: bool) -> None:
        topic = self._offer
        if yes:
            self._study_hide_offer()
            self._study_start(topic or study.FREE_TOPIC)
        else:
            self._study_hide_offer(declined=True)
            self.say("[SMILE] Va bene! Se cambi idea, chiamami.")

    def _study_start(self, topic: str, ask: bool = True) -> None:
        if self._study:
            return
        vault = getattr(self.assistant.memory, "vault", None) or (self.root / "data" / "vault")
        path = study.start_map(study.map_path(vault, topic, datetime.now().strftime("%Y-%m-%d")), topic)
        self._study = {"topic": topic, "path": path}
        self.assistant.study_topic = topic
        if self._look is None:
            self._teacher(True)
        avail_h = QGuiApplication.primaryScreen().availableGeometry().height()
        self._resize_sprite(max(self._base_h, min(int(self._base_h * self.detector.cfg["scale"]), avail_h - 130)))
        self._board = StudyBoard()
        self._board.finished.connect(self._study_end)
        self._board.set_map(path.read_text(encoding="utf-8"))
        self._board.move(max(0, self.x() - self._board.width() - 12), max(0, self.y()))
        self._board.show()
        if ask:
            self._ask(study.FREE_PROMPT if topic == study.FREE_TOPIC else study.ACCEPT_PROMPT.format(topic=topic))

    def _resize_sprite(self, h: int) -> None:
        br = self.frameGeometry().bottomRight()
        self.sprites.height, self.sprites._cache, self.sprites._comp, self.sprites._ov = h, {}, {}, {}
        self.sprite_h = h
        self._fit_size()
        self._set_sprite()
        self.move(br.x() - self.frameGeometry().width() + 1, br.y() - self.frameGeometry().height() + 1)

    def _study_apply(self, reply: Reply) -> None:
        if self._study and not (reply.map or reply.mapset) and reply.board is None:
            # she often writes the map in a ```markdown block instead of the tag: take it as the new map
            reply.mapset = next((c for lang, c in reply.code_blocks if lang.lower() in ("markdown", "md")), None)
        if not (reply.map or reply.mapset or reply.board is not None):
            return
        if not self._study:
            self._study_start(study.FREE_TOPIC, ask=False)   # she (or the player) wants the map/board: open them
        if not self._study or self._board is None:
            return
        if reply.mapset:
            study.set_map(self._study["path"], reply.mapset)
        if reply.map:
            study.append_map(self._study["path"], "\n\n".join(reply.map))
        if reply.map or reply.mapset:
            self._board.set_map(self._study["path"].read_text(encoding="utf-8"))
        if reply.board is not None:
            self._board.set_board(reply.board)
        for what, via in reply.pdf:
            self._pdf(what, via)

    def _pdf(self, what: str, via: str) -> None:
        text = self._study["path"].read_text(encoding="utf-8") if what == "mappa" else self._board.board.toPlainText()
        if not text.strip():
            return self.say(f"[CONCERNED] La {what} è ancora vuota, non c'è niente da mettere nel PDF.", speak=False)
        cfg = {**pdfout.DEFAULTS, **self.cfg.get("pdf", {})}
        folder = Path(cfg["folder"]) if cfg["folder"] else self.root / "data" / "vault" / "Studio" / "PDF"
        topic, day = self._study["topic"], datetime.now().strftime("%Y-%m-%d")

        def job():
            files = pdfout.make(what, text, topic, folder, day)
            if via == "whatsapp":
                pdfout.whatsapp(list(files), cfg)
            return files, (pdfout.mail(list(files), cfg) if via == "email" else None)

        def done(res):
            if res is None:
                return self.say("[SAD] Non sono riuscita a creare il PDF.", speak=False)
            (pdf, _), err = res
            msg = f"Ho salvato il PDF della {what} in {pdf.parent} (con la copia Word modificabile)."
            if via == "whatsapp":
                msg += " Ho aperto WhatsApp Web con i file già copiati: scegli la chat e premi Ctrl+V, poi Invio."
            if via == "email":
                msg += " L'ho mandato anche per email." if not err else f" Per l'email non ci sono riuscita: {err}."
            self.say("[CONTENT] " + msg, speak=False)
        w = SenseWorker(job)
        w.done.connect(done)
        self._keep(w)
        w.start()

    def _study_end(self) -> None:
        if not self._study:
            return
        self._study = None
        self.assistant.study_topic = None
        if self._board is not None:
            self._board.close()
            self._board = None
        self._resize_sprite(self._base_h)
        self._teacher(False)
        self.say("[CONTENT] Bel lavoro, {n}! Ho salvato la mappa nella cartella Studio del tuo archivio: ripassala quando vuoi.".replace("{n}", self._player_name()))

    def _initiative_tick(self) -> None:
        idle = sysinfo.idle_seconds()
        self._phone_tick(idle)
        if idle >= 300:
            self._active_since = time.time()   # a real break resets the "working for N minutes" clock
        msgs = self.assistant.memory.messages
        age = time.time() - msgs[-1]["ts"] if msgs else None
        busy = self.busy or self._init_busy or self._glancing or not self.isVisible()
        d = self.initiative.decide(datetime.now(), time.time(), idle, time.time() - self._active_since, age,
                                   sysinfo.foreground_is_fullscreen(), busy)
        if d is None:
            return
        kind, info = d
        if kind == "break":
            self._active_since = time.time()
        self._init_busy = True
        w = InitiativeWorker(self.assistant, self.pill.mode(), kind, info)
        w.done.connect(self._on_initiative)
        self._keep(w)
        w.start()

    def _on_initiative(self, reply, _kind: str) -> None:
        self._init_busy = False
        if reply is not None and not self.busy:
            self.show_reply(reply)

    def toggle_mute(self) -> None:
        self.muted = not self.muted
        if self.muted:
            self.player.stop()
        save_user_setting(["muted"], self.muted, self.root)
        self._apply_mute_icon()

    def _apply_mute_icon(self) -> None:
        self.mute.setText("🔇" if self.muted else "🔊")
        self.mute.setToolTip("Riattiva la voce" if self.muted else "Silenzia la voce")

    def shutdown(self) -> None:
        """Called on app quit: don't leave worker threads blocked on a confirmation or the network."""
        self.confirm.cancel_all()
        self.player.stop()
        self.phone.stop()
        for w in self._workers:
            if w.isRunning() and not w.wait(3000):
                w.terminate()   # process is exiting anyway

    def restart(self) -> None:
        subprocess.Popen([sys.executable, "-m", "monika"], cwd=str(self.root))   # noqa: S603
        QApplication.instance().quit()

    # ---- window behaviour ------------------------------------------------------------------------
    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self.activateWindow()   # frameless tool windows don't always take keyboard focus on click
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_at = e.globalPosition().toPoint()
            if self.type_timer.isActive():   # click on the bubble finishes the typewriter
                self._shown = len(self._full)
                self.text.setPlainText(self._full)
                self._fit()
        e.accept()

    def mouseMoveEvent(self, e) -> None:
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)
        else:
            self._on_hover(e.position())

    def leaveEvent(self, e) -> None:
        self._react_tick()
        self.touch.leave(time.monotonic())

    def mouseReleaseEvent(self, e) -> None:
        if self._drag is not None:
            moved = self._press_at is not None and (e.globalPosition().toPoint() - self._press_at).manhattanLength() > 5
            self._drag = None
            if moved:
                save_user_setting(["ui", "position"], [self.x(), self.y()], self.root)
            elif self._touchable() and (hit := self._sprite_pos(e.position())):
                r = self.touch.click(*hit, time.monotonic())
                if r:
                    self._react(r)

    def contextMenuEvent(self, e) -> None:
        m = QMenu(self)
        m.addAction(f"Voce: {self.speaker.status}").setEnabled(False)
        top = QAction("Sempre in primo piano", m, checkable=True, checked=bool(self.windowFlags() & Qt.WindowStaysOnTopHint))
        top.toggled.connect(self._set_on_top)
        m.addAction(top)
        if autostart.supported():
            auto = QAction("Avvia con Windows", m, checkable=True, checked=autostart.is_enabled())
            auto.toggled.connect(lambda on: autostart.set_enabled(on, self.root))
            m.addAction(auto)
        if self._study:
            m.addAction("Termina la modalità studio", self._study_end)
        else:
            m.addAction("Studiamo insieme (modalità studio)", lambda: self._study_start(study.FREE_TOPIC))
        sw = QAction("Offri aiuto quando mi vede studiare", m, checkable=True, checked=self.detector.cfg["enabled"])
        sw.toggled.connect(self._set_study_watch)
        m.addAction(sw)
        dk = QAction("Evento a sorpresa all'avvio", m, checkable=True, checked=self.cfg.get("doki_event", {}).get("enabled", True))
        dk.toggled.connect(self._set_doki_event)
        m.addAction(dk)
        ini = QAction("Iniziativa di Monika (parla per prima)", m, checkable=True, checked=self.initiative.cfg["enabled"])
        ini.toggled.connect(self._set_initiative)
        m.addAction(ini)
        tch = QAction("Reagisce al mouse (carezze e colpetti)", m, checkable=True, checked=self.touch.enabled)
        tch.toggled.connect(self._set_touch)
        m.addAction(tch)
        m.addAction("Manutenzione e pulizia del PC (con Claude)", lambda: self._maintenance())
        m.addAction("Libera la RAM", lambda: self._ram_clean())
        m.addAction("Piani proposti da Monika", self._show_plans)
        m.addAction("Scansiona e velocizza la rete", lambda: self._network())
        net = QAction("Rete: controllo automatico", m, checkable=True, checked=self.net_timer.isActive())
        net.toggled.connect(self._set_network_auto)
        m.addAction(net)
        m.addAction("Ripristina il DNS di prima", self._network_restore)
        ph = QAction("Monika sul telefono (chibi, decide lei)", m, checkable=True, checked=self.phone.cfg["enabled"])
        ph.toggled.connect(self._set_phone)
        m.addAction(ph)
        if self.phone.httpd:
            m.addAction("Mostra il QR del telefono", self._phone_qr)
        sn = QAction("Sensi: schermi, audio, microfono e webcam (decide lei)", m, checkable=True, checked=self.sense_cfg["enabled"])
        sn.toggled.connect(self._set_senses)
        m.addAction(sn)
        m.addAction("Dimentica tutto (azzera memoria)", self._forget)
        m.addSeparator()
        m.addAction("Esci", QApplication.instance().quit)
        m.exec(e.globalPos())

    def _set_initiative(self, on: bool) -> None:
        self.initiative.cfg["enabled"] = on
        save_user_setting(["initiative", "enabled"], on, self.root)

    def _set_doki_event(self, on: bool) -> None:
        self.cfg.setdefault("doki_event", {})["enabled"] = on
        save_user_setting(["doki_event", "enabled"], on, self.root)

    def _set_study_watch(self, on: bool) -> None:
        self.detector.cfg["enabled"] = on
        save_user_setting(["study", "enabled"], on, self.root)

    def _set_touch(self, on: bool) -> None:
        self.touch.cfg["enabled"] = on
        save_user_setting(["touch", "enabled"], on, self.root)

    def _set_on_top(self, on: bool) -> None:
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()
        save_user_setting(["ui", "always_on_top"], on, self.root)

    def _forget(self) -> None:
        if QMessageBox.question(self, "Memoria", "Vuoi davvero che dimentichi tutto di te?") == QMessageBox.Yes:
            self.assistant.memory.clear()
            self.say("[SAD] Fatto... ho dimenticato tutto. Ricominciamo da capo, ti va?")
