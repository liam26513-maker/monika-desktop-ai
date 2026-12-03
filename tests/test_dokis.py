import random

from PySide6.QtGui import QPixmap

from monika import dokis
from monika.persona import build_system_prompt


def test_pick_respects_chance_and_switch():
    assert dokis.pick({"enabled": False, "chance": 1}) is None
    assert dokis.pick({"enabled": True, "chance": 0}) is None
    assert dokis.pick({"enabled": True, "chance": 1}, random.Random(1)) in dokis.DOKIS


def test_every_line_has_a_tag_and_the_cut_is_cut():
    for d in dokis.DOKIS.values():
        assert d.greet.startswith("[") and d.cut.startswith("[") and d.cut.endswith("—")
    assert all(a.startswith("[") for a in dokis.APOLOGIES)


def test_persona_plays_dumb_only_after_the_event():
    assert "SEGRETO" not in build_system_prompt("gemini", [])
    assert "Sayori" in build_system_prompt("gemini", [], doki="Sayori")
