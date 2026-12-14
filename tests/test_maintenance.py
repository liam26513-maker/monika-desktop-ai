import json
import os
import time

from monika import maintenance as mt


def _old(p, text, days=90):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    t = time.time() - days * 86400
    os.utime(p, (t, t))
    return p


def test_scan_finds_old_and_duplicates_but_protects_work(tmp_path):
    old = _old(tmp_path / "vecchio.txt", "aaaa")
    _old(tmp_path / "a.bin", "same-content", days=100)
    copy = _old(tmp_path / "a (1).bin", "same-content", days=50)
    _old(tmp_path / "progetto" / ".git" / "x", "1")
    _old(tmp_path / "progetto" / "codice.py", "print()")
    _old(tmp_path / "tesi" / "capitolo1.docx", "vecchio capitolo")
    (tmp_path / "tesi" / "capitolo2.docx").write_text("oggi")
    got = {c["path"]: c for c in mt.scan_files([tmp_path])}
    assert str(old) in got and "copia identica" in got[str(copy)]["why"]
    assert not any("progetto" in p or "tesi" in p for p in got)


def test_only_known_ids_are_acted_on():
    files = [{"id": "F0", "path": "x", "size": 1, "why": "w"}]
    plan = mt.judge(lambda p: "ok " + json.dumps({"delete": ["F0", "F9", "C:/Windows"], "close": ["P0"]}), "M", files, [], [])
    assert plan["delete"] == files and plan["close"] == [] and plan["disable"] == []
    assert mt.wanted("fai la manutenzione del pc") and mt.wanted("pulisci il computer") and not mt.wanted("pulisci la lavagna")
