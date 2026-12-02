import pytest

from monika.router import Router, classify_heuristic


class G:
    def __init__(self, verdict="light"):
        self.verdict, self.calls = verdict, 0

    def classify(self, text):
        self.calls += 1
        if self.verdict == "boom":
            raise RuntimeError("quota")
        return self.verdict


@pytest.mark.parametrize("text", [
    "apri il blocco note", "scrivi uno script python che rinomina i file", "guarda il mio schermo e dimmi cosa vedi",
    "c'è un errore in questo codice", "sposta il pdf nella cartella documenti", "```x```", "x" * 500,
    "puoi analizzare questo documento?", r"leggi C:\Users\me\a.txt"])
def test_heavy(text):
    assert classify_heuristic(text) == "heavy"


@pytest.mark.parametrize("text", ["ciao!", "come stai oggi?", "dimmi una battuta", "grazie mille", "ehi sei qui"])
def test_light(text):
    assert classify_heuristic(text) == "light"


def test_forced_modes():
    r = Router(G(), object())
    assert r.choose("apri chrome", "calm").engine == "gemini"
    assert r.choose("ciao", "smart").engine == "claude"


def test_auto_uses_heuristic_without_spending_a_call():
    g = G()
    r = Router(g, object())
    assert r.choose("apri il file", "auto").engine == "claude" and g.calls == 0


def test_auto_ambiguous_asks_classifier_then_falls_back_to_length():
    long_but_ambiguous = "mi piacerebbe sapere cosa pensi della differenza fra vivere in città e in campagna"
    assert classify_heuristic(long_but_ambiguous) is None
    assert Router(G("heavy"), object()).choose(long_but_ambiguous, "auto").engine == "claude"
    assert Router(G("light"), object()).choose(long_but_ambiguous, "auto").engine == "gemini"
    assert Router(G("boom"), object()).choose(long_but_ambiguous, "auto").engine == "gemini"  # classifier down -> length rule


def test_missing_engine_degrades_with_notice():
    r = Router(None, object()).choose("ciao", "calm")
    assert r.engine == "claude" and "gemini" in r.notice
    r = Router(G(), None).choose("apri chrome", "smart")
    assert r.engine == "gemini" and r.notice


def test_no_engine_at_all_is_a_clear_error():
    with pytest.raises(RuntimeError, match="API"):
        Router(None, None).choose("ciao", "auto")


def test_followups_stick_to_claude_but_chitchat_does_not():
    r = Router(G(), object())
    for t in ("sì, fallo", "ok vai pure", "no, annulla", "grazie", "e quella di ieri?"):
        assert r.choose(t, "auto", sticky="claude").engine == "claude", t
        assert r.choose(t, "auto", sticky=None).engine == "gemini", t
    assert r.choose("ciao!", "auto", sticky="claude").engine == "gemini"       # a plain greeting is still light
    assert r.choose("ciao", "calm", sticky="claude").engine == "gemini"          # forced modes ignore stickiness
