"""The mouse as a hand: stroking her head, poking her. Pure logic (no Qt): the UI feeds it positions inside her sprite."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

DEFAULTS = {"enabled": True, "head_y": (0.02, 0.42), "head_x": (0.18, 0.82), "line_gap_s": 12.0, "poke_spam": 4}

LINES = {
    1: ["Oh! ...Hehe.", "Mh? Mi stai accarezzando?", "Ah, che dolce."],
    2: ["Mmh... questo mi piace.", "Che bella sensazione...", "Continua pure, Giocatore."],
    3: ["Potrei abituarmi a questo.", "Ahah, mi fai arrossire!", "Sei gentile, sai?"],
    "end": ["Grazie... ne avevo bisogno.", "Hehe, già finito? Va bene.", "Mi hai fatto stare bene."],
    "poke_head": ["Ehi!", "Ah! Mi hai fatto sobbalzare.", "Mh? Dimmi."],
    "poke_body": ["Ehi, cosa fai? Ahah.", "Attento, Giocatore~", "Ma dai!"],
    "spam": ["Ahi, piano! Ti ho visto, eh.", "Ok, ok! Ti ho notato. Più piano, per favore."],
}
STAGE_TAG = {1: "SHY", 2: "CONTENT", 3: "LAUGH"}


@dataclass
class Reaction:
    tag: str
    hold_s: float
    line: str | None = None
    event: str | None = None   # what to tell the LLM about ("il Giocatore ti ha accarezzato...")


@dataclass
class Touch:
    cfg: dict = field(default_factory=dict)
    stage: int = 0
    _path: float = 0.0
    _rev: int = 0
    _dir: int = 0
    _last: tuple | None = None
    _last_t: float = -1e9
    _t0: float = 0.0
    _line_t: float = -1e9
    _pokes: list = field(default_factory=list)
    _told: bool = False

    def __post_init__(self):
        self.cfg = {**DEFAULTS, **(self.cfg or {})}

    @property
    def enabled(self) -> bool:
        return bool(self.cfg["enabled"])

    def zone(self, x: float, y: float, w: float, h: float) -> str | None:
        if not (0 <= x < w and 0 <= y < h):
            return None
        (y0, y1), (x0, x1) = self.cfg["head_y"], self.cfg["head_x"]
        return "head" if y0 * h <= y <= y1 * h and x0 * w <= x <= x1 * w else "body"

    def _line(self, kind, now: float, force: bool = False) -> str | None:
        if not force and now - self._line_t < self.cfg["line_gap_s"]:
            return None
        self._line_t = now
        return random.choice(LINES[kind])

    # ---- stroking ---------------------------------------------------------------------------------
    def move(self, x: float, y: float, w: float, h: float, now: float) -> Reaction | None:
        if not self.enabled or self.zone(x, y, w, h) != "head":
            return None
        if now - self._last_t > 0.9:   # a new stroke: start counting from zero
            self._path, self._rev, self._dir, self.stage, self._t0, self._told = 0.0, 0, 0, 0, now, False
        if self._last is not None and now - self._last_t <= 0.9:
            dx, dy = x - self._last[0], y - self._last[1]
            dist = math.hypot(dx, dy)
            if dist < 150:   # a jump is not a stroke
                self._path += dist
                if abs(dx) >= 3:
                    d = 1 if dx > 0 else -1
                    if self._dir and d != self._dir:
                        self._rev += 1
                    self._dir = d
        self._last, self._last_t = (x, y), now
        new = (3 if self._path >= 1800 and self._rev >= 20 and now - self._t0 >= 6 else
               2 if self._path >= 700 and self._rev >= 8 else
               1 if self._path >= 140 and self._rev >= 2 else 0)
        if new > self.stage:
            self.stage = new
            ev = None if self._told else "il Giocatore ti sta accarezzando la testa con il mouse"
            self._told = True
            return Reaction(STAGE_TAG[new], 2.0, self._line(new, now, force=new > 1), ev)
        return None

    def tick(self, now: float) -> Reaction | None:
        """Called a few times a second while a stroke may be ending."""
        if self.stage and now - self._last_t > 0.9:
            s, self.stage, self._path, self._rev = self.stage, 0, 0.0, 0
            return Reaction("SMILE", 1.5, self._line("end", now, force=True) if s >= 2 else None,
                            "il Giocatore ha smesso di accarezzarti" if s >= 2 else None)
        return None

    def leave(self, now: float) -> Reaction | None:
        self._last = None
        return self.tick(now + 1.0)

    # ---- poking ---------------------------------------------------------------------------------
    def click(self, x: float, y: float, w: float, h: float, now: float) -> Reaction | None:
        z = self.zone(x, y, w, h)
        if not self.enabled or z is None:
            return None
        self._pokes = [t for t in self._pokes if now - t < 5.0] + [now]
        if len(self._pokes) >= self.cfg["poke_spam"]:
            self._pokes.clear()
            return Reaction("CONCERNED", 2.5, self._line("spam", now, force=True), "il Giocatore ti sta punzecchiando di continuo")
        return Reaction("SURPRISED", 1.5, self._line("poke_head" if z == "head" else "poke_body", now, force=True))
