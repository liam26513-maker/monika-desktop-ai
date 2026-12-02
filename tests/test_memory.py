from monika.memory import Memory


def test_persists_and_dedupes(tmp_path):
    m = Memory(tmp_path / "m.json")
    assert m.add_fact("Si chiama Luca") and not m.add_fact("si chiama luca")
    m.add_message("user", "ciao")
    m.add_message("assistant", "ehi", engine="gemini")
    m2 = Memory(tmp_path / "m.json")
    assert m2.fact_texts() == ["Si chiama Luca"] and len(m2.messages) == 2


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


def test_facts_are_unlimited_by_default(tmp_path):
    m = Memory(tmp_path / "m.json")
    for i in range(300):
        m.add_fact(f"fatto numero {i}")
    assert len(Memory(tmp_path / "m.json").fact_texts()) == 300


def test_relevant_facts_prefers_what_matches_and_keeps_recent(tmp_path):
    m = Memory(tmp_path / "m.json")
    for i in range(200):
        m.add_fact(f"dettaglio inutile {i}")
    m.add_fact("Il gatto del Giocatore si chiama Briciola", )
    for i in range(30):
        m.add_fact(f"altro ricordo recente {i}")
    got = m.relevant_facts("come sta il mio gatto?")
    assert "Il gatto del Giocatore si chiama Briciola" in got and "altro ricordo recente 29" in got
    assert len(got) <= 55 < len(m.fact_texts())
    assert m.relevant_facts("ciao", k=500) == m.fact_texts()


def test_vault_mirrors_facts_and_log_and_follows_outside_edits(tmp_path):
    v = tmp_path / "vault"
    m = Memory(tmp_path / "m.json", vault=v)
    m.add_fact("Ama il tè verde")
    m.add_message("user", "ciao")
    m.add_message("assistant", "[SMILE] ehi!", engine="gemini")
    assert "- Ama il tè verde" in (v / "Fatti.md").read_text(encoding="utf-8")
    log = next((v / "Conversazioni").glob("*.md")).read_text(encoding="utf-8")
    assert "**Giocatore**" in log and "**Monika (gemini)**" in log and "[SMILE]" not in log
    # the user edits the file in Obsidian: add one fact, delete another
    f = v / "Fatti.md"
    f.write_text(f.read_text(encoding="utf-8").replace("- Ama il tè verde\n", "- Suona il piano\n"), encoding="utf-8")
    assert m.fact_texts() == ["Suona il piano"]
    assert Memory(tmp_path / "m.json", vault=v).fact_texts() == ["Suona il piano"]


def test_vault_is_seeded_from_existing_memory_json(tmp_path):
    Memory(tmp_path / "m.json").add_fact("vecchio fatto")
    m = Memory(tmp_path / "m.json", vault=tmp_path / "vault")
    assert "- vecchio fatto" in (tmp_path / "vault" / "Fatti.md").read_text(encoding="utf-8") and m.fact_texts() == ["vecchio fatto"]


def test_player_name_is_read_from_facts_but_not_from_other_names(tmp_path):
    m = Memory(tmp_path / "m.json")
    assert m.player_name() is None
    m.add_fact("Il gatto del Giocatore si chiama Briciola")
    assert m.player_name() is None
    m.add_fact("Il Giocatore si chiama Manlio")
    assert m.player_name() == "Manlio"
    m2 = Memory(tmp_path / "m2.json"); m2.add_fact("Mi chiamo Ada"); assert m2.player_name() == "Ada"


def test_prompt_tells_her_to_use_the_name():
    from monika.persona import build_system_prompt
    assert "si chiama Manlio. Rivolgiti a lui chiamandolo Manlio" in build_system_prompt("gemini", [], name="Manlio")
    assert "IL SUO NOME" not in build_system_prompt("gemini", [])
