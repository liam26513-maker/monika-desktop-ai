from monika import study
from monika.persona import build_system_prompt
from monika.textproc import clean_for_speech, parse_reply


def test_detector_needs_a_streak_then_cools_down():
    d = study.Detector({"hits": 3, "cooldown_min": 60, "declined_cooldown_min": 240})
    t = "Appunti di biologia - Google Chrome"
    assert d.feed(t, 0) is None and d.feed(t, 20) is None
    assert d.feed("YouTube - Musica", 30) is None            # a break in the streak resets it
    assert d.feed(t, 40) is None and d.feed(t, 60) is None
    assert d.feed(t, 80) == "Appunti di biologia"             # offered once, browser suffix removed
    assert d.feed(t, 100) is None and d.feed(t, 3000) is None  # quiet during the cooldown
    d.declined(4000)
    assert all(d.feed(t, 4000 + i) is None for i in range(10))
    assert not study.looks_like_study("Visual Studio Code") and study.looks_like_study("Ripasso capitolo 3")


def test_map_and_board_tags_are_parsed_and_never_spoken():
    raw = "[SMILE] Guarda la lavagna.\n[[MAP: ## Cellula\n- **nucleo**]]\n[[BOARD: 2+2=4]]\n[[BOARD: x=1]]"
    r = parse_reply(raw)
    assert r.map == ["## Cellula\n- **nucleo**"] and r.board == "x=1" and r.text == "Guarda la lavagna."
    assert "MAP" not in clean_for_speech(raw) and "BOARD" not in clean_for_speech(raw)


def test_map_file_is_created_and_appended(tmp_path):
    p = study.start_map(study.map_path(tmp_path, "La Cellula!", "2026-01-02"), "La Cellula!")
    study.append_map(p, "- nucleo")
    assert p.name == "2026-01-02-la-cellula.md" and p.read_text(encoding="utf-8") == "# La Cellula!\n\n- nucleo\n\n"


def test_persona_has_study_section_only_in_study_mode():
    assert "MODALITÀ STUDIO" not in build_system_prompt("gemini", [])
    assert "«Chimica»" in build_system_prompt("gemini", [], study="Chimica")


def test_mapset_and_empty_board_tags():
    from monika.textproc import clean_for_speech, parse_reply
    r = parse_reply("[SMILE] Fatto.\n[[MAPSET: # Nuova\n- uno]]\n[[BOARD:]]")
    assert r.mapset == "# Nuova\n- uno" and r.board == "" and r.map == [] and r.text == "Fatto."
    assert "MAPSET" not in clean_for_speech("a [[MAPSET: x]] b")


def test_placeholder_notes_never_reach_the_map(tmp_path):
    p = tmp_path / "m.md"
    study.set_map(p, "## A\n- uno\n- (to be completed: hidden by the bottom bar, scroll down)")
    study.append_map(p, "- due\n(da completare: scorri giù)")
    assert p.read_text(encoding="utf-8").split() == ["##", "A", "-", "uno", "-", "due"]


def test_pdf_tag_destinations():
    from monika.textproc import parse_reply
    r = parse_reply("[SMILE] Ok\n[[PDF: mappa, WhatsApp]]\n[[PDF: lavagna, mail]]\n[[PDF: mappa]]")
    assert r.pdf == [("mappa", "whatsapp"), ("lavagna", "email"), ("mappa", "")]


def test_pdf_request_is_recognised_locally():
    from monika.pdfout import intent
    assert intent("mandami la mappa su WhatsApp") == ("mappa", "whatsapp")
    assert intent("mandamela per favore") == ("mappa", "whatsapp")
    assert intent("fammi il pdf della lavagna") == ("lavagna", "")
    assert intent("mandala per email, la lavagna") == ("lavagna", "email")
    assert intent("aggiungi ciò che vedi") is None and intent("la mappa non è cambiata") is None


def test_single_bracket_tags_and_silent_never_shown():
    from monika.textproc import is_silent, parse_reply
    raw = "[ACC: ribbon_def]\n\n[SILENT]"
    assert is_silent(raw) and is_silent("[SILENT]") and not is_silent("[SMILE] ciao")
    r = parse_reply("[SMILE] Ciao.\n[ACC: ribbon_def]\n[SILENT]")
    assert "ACC" not in r.text and "SILENT" not in r.text and r.text == "Ciao."
