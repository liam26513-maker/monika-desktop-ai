from monika.textproc import clean_for_speech, parse_reply


def test_leading_tag_is_parsed_and_hidden():
    r = parse_reply("[TEASING] Ciao Giocatore!")
    assert r.tag == "TEASING" and r.text == "Ciao Giocatore!"


def test_aliases_and_unknown_tags_are_safe():
    assert parse_reply("[happy] ciao").tag == "SMILE"
    assert parse_reply("[BLUSH] ciao").tag == "SHY"
    r = parse_reply("[QUALCOSA_DI_STRANO] ciao")
    assert r.tag == "SMILE" and "[" not in r.text


def test_missing_tag_defaults_to_smile():
    assert parse_reply("ciao").tag == "SMILE"


def test_midsentence_tags_never_reach_the_user():
    assert "[" not in parse_reply("[SMILE] Bene [EXCITED] benissimo").text
    assert "[ok]" in parse_reply("[SMILE] usa la lista [ok] qui").text  # non-tags are left alone


def test_hidden_memory_directive():
    r = parse_reply("[SMILE] Piacere!\n[[REMEMBER: Si chiama Manlio]]")
    assert r.memories == ["Si chiama Manlio"] and "REMEMBER" not in r.text


def test_code_blocks_extracted_and_replaced_in_bubble():
    r = parse_reply("[SERIOUS] Ecco:\n```python\nprint('x')\nprint('y')\n```\nFatto.")
    assert r.code_blocks == [("python", "print('x')\nprint('y')")]
    assert "```" not in r.text and "2 righe" in r.text and "Fatto." in r.text


def test_speech_cleaning():
    t = clean_for_speech("[SMILE] Guarda C:\\Users\\manlio\\Documents\\progetti\\file.txt e https://x.it `ls` **ok**\n```py\nx=1\n```")
    assert t == "Guarda un percorso e un link ls ok"
    assert clean_for_speech("[[REMEMBER: x]] ciao") == "ciao"
    assert clean_for_speech("Apri /home/user/progetti/app/main.py ora") == "Apri un percorso ora"


def test_speech_truncates_at_sentence():
    s = "Prima frase lunga. " * 40
    out = clean_for_speech(s, max_chars=100)
    assert len(out) <= 100 and out.endswith(".")
