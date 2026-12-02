from datetime import datetime

from monika.assistant import Assistant
from monika.initiative import Initiative, prompt_for
from monika.memory import Memory
from monika.router import Router
from monika.textproc import clean_for_speech, parse_reply

DAY = datetime(2026, 12, 2, 15, 0)


def ini(**cfg):
    return Initiative(cfg)


def test_greets_once_after_a_long_absence_and_never_when_just_chatting():
    i = ini()
    k = i.decide(DAY, 1000, idle_s=5, session_s=5, last_chat_age_s=5 * 3600)
    assert k and k[0] == "greeting" and "5 ore" in prompt_for(*k)
    assert i.decide(DAY, 1000 + 99999, 5, 5, 5 * 3600) is None             # greeting decided once per launch
    assert ini().decide(DAY, 1000, 5, 5, last_chat_age_s=600) is None      # talked 10 min ago: no greeting


def test_idle_fires_once_per_idle_period_and_respects_the_gap_and_daily_cap():
    i = ini(idle_min=20, min_gap_min=25, max_per_day=2)
    i.greeted = True
    assert i.decide(DAY, 10_000, 19 * 60, 0, 60) is None
    assert i.decide(DAY, 10_000, 20 * 60 + 5, 0, 60)[0] == "idle"
    assert i.decide(DAY, 10_030, 20 * 60 + 35, 0, 60) is None              # inside min gap
    assert i.decide(DAY, 10_000 + 26 * 60, 3 * 3600, 0, 60) is None        # long idle: only the first check after the threshold
    j = ini(max_per_day=1); j.greeted = True
    assert j.decide(DAY, 0, 20 * 60 + 5, 0, 60) and j.decide(DAY, 99_999, 20 * 60 + 5, 0, 60) is None


def test_break_late_night_and_quiet_situations():
    i = ini(); i.greeted = True
    assert i.decide(DAY, 5000, 10, 101 * 60, 60)[0] == "break"
    night = datetime(2026, 12, 3, 1, 30)
    k = i.decide(night, 99_000, 10, 60, 60)
    assert k[0] == "late" and "01:30" in prompt_for(*k)
    assert i.decide(night, 199_000, 10, 60, 60) is None                    # once per night
    q = ini(); q.greeted = True
    assert q.decide(DAY, 5000, 10, 101 * 60, 60, fullscreen=True) is None  # game/video in front
    assert q.decide(DAY, 5000, 10, 101 * 60, 60, busy=True) is None
    assert ini(enabled=False).decide(DAY, 5000, 10, 101 * 60, 60) is None


class Eng:
    def __init__(self, reply): self.reply, self.calls = reply, []

    def chat(self, system, history, text, **kw):
        self.calls.append((system, text, kw)); return self.reply

    def classify(self, text): return "light"


def make(tmp_path, reply, wardrobe=("def", "santa")):
    for o in wardrobe:
        (tmp_path / "assets" / "sprites" / o).mkdir(parents=True)
    g = Eng(reply)
    return Assistant({"ui": {"outfit": "def"}}, Memory(tmp_path / "m.json"), Router(g, None), None, tmp_path), g


def test_initiate_speaks_silently_without_tools_and_can_stay_quiet(tmp_path):
    a, g = make(tmp_path, "[TEASING] Ehi, sono qui.")
    r = a.initiate("calm", "idle", {"idle": 25})
    assert r.text == "Ehi, sono qui." and g.calls[0][2]["toolbox"] is None and "iniziativa" in g.calls[0][1]
    assert a.memory.messages[0]["text"] == "(Monika prende l'iniziativa: idle)"
    quiet, _ = make(tmp_path / "q", "[SILENT]")
    assert quiet.initiate("calm", "idle", {"idle": 25}) is None


def test_she_can_change_clothes_only_into_installed_ones(tmp_path):
    a, g = make(tmp_path, "[EXCITED] Natale! [[OUTFIT: santa]]")
    r = a.respond("ciao", "calm")
    assert r.outfit == "santa" and "[[" not in r.text and a.cfg["ui"]["outfit"] == "santa"
    assert "GUARDAROBA" in g.calls[0][0] and "santa" in g.calls[0][0]
    g.reply = "[SMILE] Ora il nero. [[OUTFIT: blackdress]]"            # not installed
    r2 = a.respond("e adesso?", "calm")
    assert r2.outfit is None and a.cfg["ui"]["outfit"] == "santa"
    assert parse_reply("[SMILE] x [[OUTFIT: bikini]]").outfit is None
    assert "OUTFIT" not in clean_for_speech("Eccomi [[OUTFIT: santa]]")


def test_prompt_mentions_privileges(tmp_path):
    from monika.persona import build_system_prompt
    assert "AMMINISTRATORE: puoi" in build_system_prompt("claude", [], elevated=True)
    assert "run_admin.bat" in build_system_prompt("claude", [], elevated=False)
    assert "GUARDAROBA" not in build_system_prompt("gemini", [])
