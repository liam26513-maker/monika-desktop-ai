import pytest

from monika.assistant import Assistant
from monika.memory import Memory
from monika.router import Router


class Eng:
    def __init__(self, name, reply=None, fail=False):
        self.name, self.reply, self.fail, self.calls = name, reply or f"[SMILE] da {name}", fail, []

    def chat(self, system, history, text, **kw):
        self.calls.append((system, history, text))
        if self.fail:
            raise RuntimeError("giù")
        return self.reply

    def classify(self, text):
        return "light"


def make(tmp_path, g=None, c=None):
    mem = Memory(tmp_path / "m.json")
    return Assistant({}, mem, Router(g, c), None, tmp_path), mem


def test_memory_is_shared_across_engines(tmp_path):
    g, c = Eng("gemini", "[SMILE] piacere\n[[REMEMBER: Si chiama Luca]]"), Eng("claude")
    a, mem = make(tmp_path, g, c)
    r1 = a.respond("ciao sono Luca", "calm")
    assert r1.engine == "gemini" and r1.text == "piacere" and mem.fact_texts() == ["Si chiama Luca"]
    r2 = a.respond("apri il blocco note", "smart")
    system, history, _ = c.calls[0]
    assert r2.engine == "claude"
    assert "Si chiama Luca" in system                       # facts reach the other engine
    assert [m["role"] for m in history] == ["user", "assistant"] and "ciao sono Luca" in history[0]["text"]


def test_system_prompt_differs_per_engine(tmp_path):
    g, c = Eng("gemini"), Eng("claude")
    a, _ = make(tmp_path, g, c)
    a.respond("ciao", "calm"); a.respond("ciao", "smart")
    assert "conversazione leggera" in g.calls[0][0] and "strumenti reali" in c.calls[0][0]
    assert "[SMILE]" in g.calls[0][0]                         # tag contract is in both
    assert "[SMILE]" in c.calls[0][0]


def test_failover_to_other_engine(tmp_path):
    a, mem = make(tmp_path, Eng("gemini", fail=True), Eng("claude"))
    r = a.respond("ciao", "calm")
    assert r.engine == "claude" and "gemini non ha risposto" in r.notice
    assert mem.messages[-1]["engine"] == "claude"


def test_all_engines_failing_raises_and_stores_nothing(tmp_path):
    a, mem = make(tmp_path, Eng("gemini", fail=True), Eng("claude", fail=True))
    with pytest.raises(RuntimeError):
        a.respond("ciao", "auto")
    assert mem.messages == []


def test_stored_assistant_turn_keeps_tag_for_format_consistency(tmp_path):
    a, mem = make(tmp_path, Eng("gemini", "[TEASING] eh eh"), None)
    a.respond("ciao", "calm")
    assert mem.messages[-1]["text"] == "[TEASING] eh eh"


def test_recent_claude_answer_makes_followup_stay_on_claude(tmp_path):
    g, c = Eng("gemini"), Eng("claude")
    a, mem = make(tmp_path, g, c)
    a.respond("apri il blocco note", "auto")
    assert a.respond("sì, fallo", "auto").engine == "claude"
    mem.messages[-1]["ts"] -= 3600                                             # conversation went cold
    assert a.respond("sì, fallo", "auto").engine == "gemini"


def test_build_assistant_uses_claude_cli_without_api_key(monkeypatch, tmp_path):
    from monika.assistant import build_assistant
    from monika.llm import ClaudeClient, ClaudeCodeClient
    from monika.config import load_config
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("shutil.which", lambda n: "C:/bin/claude.exe")
    (tmp_path / "data").mkdir()
    assert isinstance(build_assistant(load_config(), root=tmp_path).router.claude, ClaudeCodeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert isinstance(build_assistant(load_config(), root=tmp_path).router.claude, ClaudeClient)   # key wins in "auto"
    monkeypatch.setattr("shutil.which", lambda n: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert build_assistant(load_config(), root=tmp_path).router.claude is None


class Eyes(Eng):
    def chat(self, system, history, text, **kw):
        self.kw = kw
        return super().chat(system, history, text, **kw)


class Screen:
    def __init__(self, color):
        self.color = color

    def screen_jpeg(self):
        import io
        from PIL import Image
        b = io.BytesIO()
        Image.new("RGB", (320, 180), self.color).save(b, "JPEG")
        return b.getvalue()


@pytest.mark.parametrize("mode,who", [("calm", "gemini"), ("smart", "claude"), ("auto", "gemini")])
def test_glance_works_in_every_mode_sends_image_without_tools_and_skips_unchanged_screens(tmp_path, mode, who):
    g, c = Eyes("gemini", "[SMILE] bel disegno"), Eyes("claude", "[SMILE] bel disegno")
    a, mem = make(tmp_path, g, c)
    a.toolbox = Screen("white")
    r = a.glance(mode)
    eng = {"gemini": g, "claude": c}[who]
    assert r.engine == who and r.text == "bel disegno" and len(eng.kw["images"]) == 1 and eng.kw["toolbox"] is None
    assert "MODALITÀ SGUARDO" in eng.calls[0][0] and mem.messages[-1]["engine"] == who
    n = len(eng.calls)
    assert a.glance(mode) is None and len(eng.calls) == n                 # same screen: no call at all
    a.toolbox.color = "black"
    assert a.glance(mode) is not None and len(eng.calls) == n + 1


def test_glance_silent_reply_is_not_shown_or_remembered(tmp_path):
    a, mem = make(tmp_path, Eyes("gemini", "[SILENT]"), None)
    a.toolbox = Screen("white")
    assert a.glance("auto") is None and mem.messages == []


def test_prompt_gets_only_relevant_facts_and_claude_knows_the_archive(tmp_path):
    from monika.memory import Memory
    mem = Memory(tmp_path / "m.json", vault=tmp_path / "vault")
    for i in range(120):
        mem.add_fact(f"ricordo banale {i}")
    mem.add_fact("Il gatto si chiama Briciola")
    for i in range(30):
        mem.add_fact(f"ricordo recente {i}")
    g, c = Eng("gemini"), Eng("claude")
    a = Assistant({}, mem, Router(g, c), None, tmp_path)
    a.respond("come sta il gatto?", "calm")
    a.respond("come sta il gatto?", "smart")
    gs, cs = g.calls[0][0], c.calls[0][0]
    assert "Briciola" in gs and "ricordo banale 3" not in gs and "pertinenti su 151" in gs
    assert "ARCHIVIO COMPLETO" in cs and "ARCHIVIO COMPLETO" not in gs     # only Claude has file tools
