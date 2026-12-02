"""When Monika speaks first. Pure decision logic (no Qt, no network): the UI feeds it the state once a minute."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

DEFAULTS = {"enabled": True, "check_s": 60, "min_gap_min": 25, "max_per_day": 6, "idle_min": 20,
            "break_after_min": 100, "away_greeting_h": 3, "late_from": 0, "late_to": 5}

PROMPTS = {
    "greeting": "(iniziativa: il Giocatore è appena tornato dopo {away}. Salutalo con calore, adatta il saluto all'ora e a quello che "
                "sai di lui, in 1-2 frasi.)",
    "idle": "(iniziativa: il Giocatore non tocca il computer da {idle} minuti. Fai una battuta leggera o chiedi come va, in 1 frase, "
            "senza essere insistente.)",
    "break": "(iniziativa: il Giocatore lavora al computer da quasi {session} minuti senza pause. Proponigli con garbo una pausa "
             "(acqua, stretching, sguardo lontano), in 1-2 frasi.)",
    "late": "(iniziativa: sono le {hour} di notte e il Giocatore è ancora sveglio al computer. Fagli notare con dolcezza l'ora tarda, "
            "in 1-2 frasi, senza fare la predica.)",
}
SILENT_NOTE = " Se non hai niente di sincero da dire rispondi esattamente [SILENT]."


@dataclass
class Initiative:
    cfg: dict = field(default_factory=dict)
    sent_today: int = 0
    last_ts: float = float("-inf")
    day: str = ""
    late_done: str = ""
    greeted: bool = False

    def __post_init__(self):
        self.cfg = {**DEFAULTS, **(self.cfg or {})}

    def decide(self, now: datetime, ts: float, idle_s: float, session_s: float, last_chat_age_s: float | None,
               fullscreen: bool = False, busy: bool = False) -> tuple[str, dict] | None:
        """-> (kind, info for the prompt) or None. `ts` is time.time() (injected for tests); `session_s` is continuous activity."""
        c = self.cfg
        if not c["enabled"] or busy or fullscreen:
            return None
        today = f"{now:%Y-%m-%d}"
        if today != self.day:
            self.day, self.sent_today, self.late_done = today, 0, ""
        if self.sent_today >= c["max_per_day"] or ts - self.last_ts < c["min_gap_min"] * 60:
            return None
        kind, info = None, {}
        if not self.greeted and idle_s < 60:
            self.greeted = True   # decide once per launch, whatever the answer
            if last_chat_age_s is None or last_chat_age_s > c["away_greeting_h"] * 3600:
                away = "un po'" if last_chat_age_s is None else f"{int(last_chat_age_s // 3600)} ore"
                kind, info = "greeting", {"away": away}
        elif idle_s >= c["idle_min"] * 60 and idle_s < c["idle_min"] * 60 + c["check_s"] * 2:
            kind, info = "idle", {"idle": int(idle_s // 60)}   # only the first check after the threshold: no repeats
        elif session_s >= c["break_after_min"] * 60 and idle_s < 60:
            kind, info = "break", {"session": int(session_s // 60)}
        elif c["late_from"] <= now.hour < c["late_to"] and self.late_done != today and idle_s < 120:
            self.late_done = today
            kind, info = "late", {"hour": f"{now:%H:%M}"}
        if kind:
            self.sent_today += 1
            self.last_ts = ts
            return kind, info
        return None


def prompt_for(kind: str, info: dict) -> str:
    return PROMPTS[kind].format(**info) + SILENT_NOTE
