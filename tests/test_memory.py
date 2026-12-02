from monika.memory import Memory


def test_persists_and_dedupes(tmp_path):
    m = Memory(tmp_path / "m.json")
    assert m.add_fact("Si chiama Manlio") and not m.add_fact("si chiama manlio")
    m.add_message("user", "ciao")
    m.add_message("assistant", "ehi", engine="gemini")
    m2 = Memory(tmp_path / "m.json")
    assert m2.fact_texts() == ["Si chiama Manlio"] and len(m2.messages) == 2


def test_history_alternates_and_starts_with_user(tmp_path):
    m = Memory(tmp_path / "m.json")
    for role, t in [("assistant", "orfano"), ("user", "a"), ("user", "b"), ("assistant", "c")]:
        m.add_message(role, t)
    assert m.history() == [{"role": "user", "text": "a\nb"}, {"role": "assistant", "text": "c"}]


def test_corrupt_file_does_not_crash(tmp_path):
    p = tmp_path / "m.json"
    p.write_text("{not json")
    assert Memory(p).messages == []


def test_fact_cap_and_clear(tmp_path):
    m = Memory(tmp_path / "m.json", max_facts=3)
    for i in range(6):
        m.add_fact(f"f{i}")
    assert m.fact_texts() == ["f3", "f4", "f5"]
    m.clear()
    assert Memory(tmp_path / "m.json").fact_texts() == []
