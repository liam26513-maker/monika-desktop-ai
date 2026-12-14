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
    _old(tmp_path / "gioco" / "gioco.dll", "1")
    _old(tmp_path / "gioco" / "dati" / "livello.pak", "livello")
    got = {c["path"]: c for c in mt.scan_files([tmp_path])}
    assert str(old) in got and "copia identica" in got[str(copy)]["why"]
    assert not any("progetto" in p or "tesi" in p for p in got) and not any("gioco" in p for p in got)


def test_only_known_ids_are_acted_on():
    files = [{"id": "F0", "path": "x", "size": 1, "why": "w"}]
    plan = mt.judge(lambda p: "ok " + json.dumps({"delete": ["F0", "F9", "C:/Windows"], "close": ["P0"]}), "M", files, [], [])
    assert plan["delete"] == files and plan["close"] == [] and plan["disable"] == []
    assert mt.wanted("fai la manutenzione del pc") and mt.wanted("pulisci il computer") and not mt.wanted("pulisci la lavagna")


def test_claude_sees_content_but_never_secrets(tmp_path):
    (tmp_path / "a.txt").write_text("riassunto\ndi storia")
    (tmp_path / "b.txt").write_text("la mia password: 1234")
    assert mt.excerpt(str(tmp_path / "a.txt")) == "riassunto di storia"
    assert "1234" not in mt.excerpt(str(tmp_path / "b.txt"))


def test_slowness_needs_repeated_high_load_then_waits():
    s = mt.Slowness(hits=3, cooldown_s=100)
    assert [s.feed(90, 5, now=1), s.feed(90, 5, now=2)] == [None, None] and "RAM 90%" in s.feed(90, 5, now=3)
    assert [s.feed(90, 5, now=4), s.feed(90, 5, now=5), s.feed(90, 5, now=6)] == [None, None, None]
    assert s.feed(10, 5, now=200) is None
    assert mt.wants_ram("il pc va lento") and mt.wants_ram("pulisci la ram") and not mt.wants_ram("pulisci la lavagna")


def test_file_changed_after_the_scan_is_left_alone(tmp_path):
    f = _old(tmp_path / "x.txt", "a")
    plan = {"delete": [{"id": "F0", "path": str(f), "size": 1, "why": "w", "mtime": 0.0}], "close": [], "disable": []}
    assert "lasciato" in mt.apply(plan, tmp_path / "bk") and f.exists()


def test_refusals_are_remembered(tmp_path):
    old = _old(tmp_path / "files" / "vecchio.txt", "aaaa")
    mt.remember_no(tmp_path / "m", files=[str(old)], apps=["discord"])
    no = mt.load_no(tmp_path / "m")
    assert mt.scan_files([tmp_path / "files"], skip=no["files"]) == []
    assert mt.allowed([{"name": "discord.exe"}, {"name": "x.exe"}], no) == [{"name": "x.exe"}]
    assert mt.keep_open("non chiudere più Discord!") == "discord"
    assert mt.keep_open("non chiudere niente") is None and mt.keep_open("perché non chiudere tutto e andare a dormire?") is None
    assert mt.wants_plans("mostrami i piani di pulizia") and not mt.wants_plans("il mio piano di studio")


def test_busy_or_reopened_apps_are_not_closed(monkeypatch):
    class P:
        closed = []

        def __init__(self, pid):
            self.pid = pid

        def name(self):
            return f"app{self.pid}.exe"

        def terminate(self):
            P.closed.append(self.pid)

    import psutil
    monkeypatch.setattr(psutil, "Process", P)
    apps = [{"name": f"app{i}.exe", "pids": [i]} for i in (1, 2, 3)]
    monkeypatch.setattr(mt, "background_apps", lambda min_mb=40: apps[:2])   # app3 has a window now
    monkeypatch.setattr(mt, "busy", lambda a, seconds=5: {"app2.exe"})
    assert mt.close_apps(apps) == (["app1.exe"], ["app2.exe"]) and P.closed == [1]
