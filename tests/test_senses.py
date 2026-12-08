import numpy as np

from monika import senses
from monika.persona import build_system_prompt
from monika.textproc import clean_for_speech, parse_reply


def test_sense_tag_is_parsed_validated_and_never_spoken():
    r = parse_reply("[SMILE] Fammi dare un'occhiata.\n[[SENSE: webcam, mic, tastiera]]")
    assert r.sense == ["webcam", "microfono"] and "SENSE" not in r.text
    assert "SENSE" not in clean_for_speech("ciao [[SENSE: schermi]]")


def test_later_expression_tags_become_moods_with_their_position():
    r = parse_reply("[SMILE] Che bello. [SAD] Peccato però.")
    assert r.tag == "SMILE" and [t for _, t in r.moods] == ["SAD"] and 0.3 < r.moods[0][0] < 0.8 and "[SAD]" not in r.text


def test_silence_is_detected():
    assert senses.is_silent(b"") and senses.is_silent(np.zeros(100, np.int16).tobytes())
    assert not senses.is_silent(np.full(100, 5000, np.int16).tobytes())


def test_persona_mentions_senses_only_when_enabled():
    assert "SENSI:" in build_system_prompt("gemini", [], senses=True)
    assert "SENSI:" not in build_system_prompt("gemini", [])
