from types import SimpleNamespace as NS

import pytest

from monika.llm import ClaudeClient, GeminiClient
from monika.tools import ToolBox


class FakeGenaiModels:
    def __init__(self, behaviours):
        self.behaviours, self.calls = behaviours, []

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        b = self.behaviours[model]
        if isinstance(b, Exception):
            raise b
        return NS(text=b)


def gemini(behaviours, models):
    fake = NS(models=FakeGenaiModels(behaviours))
    return GeminiClient("k", models, models[-1], client=fake), fake.models


def test_gemini_sends_shared_history_and_system():
    g, m = gemini({"a": "[SMILE] ciao"}, ["a"])
    out = g.chat("SYS", [{"role": "user", "text": "u1"}, {"role": "assistant", "text": "a1"}], "u2")
    assert out == "[SMILE] ciao"
    _model, contents, cfg = m.calls[0]
    assert [c.role for c in contents] == ["user", "model", "user"] and contents[2].parts[0].text == "u2"
    assert cfg.system_instruction == "SYS"


def test_gemini_walks_model_list_on_quota_error():
    g, m = gemini({"a": RuntimeError("429"), "b": "ok"}, ["a", "b"])
    assert g.chat("S", [], "x") == "ok" and [c[0] for c in m.calls] == ["a", "b"]


def test_gemini_all_models_down_raises():
    g, _ = gemini({"a": RuntimeError("429"), "b": RuntimeError("503")}, ["a", "b"])
    with pytest.raises(RuntimeError, match="Gemini"):
        g.chat("S", [], "x")


def test_gemini_classifier():
    g, _ = gemini({"a": "HEAVY"}, ["a"])
    assert g.classify("x") == "heavy"
    g, _ = gemini({"a": "light."}, ["a"])
    assert g.classify("x") == "light"


class FakeClaude:
    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


def text(t):
    return NS(type="text", text=t)


def use(i, name, inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


def test_claude_plain_reply_without_tools():
    c = ClaudeClient("k", "m", client=FakeClaude([NS(content=[text("[SMILE] ciao")], stop_reason="end_turn")]))
    assert c.chat("S", [{"role": "user", "text": "a"}], "b") == "[SMILE] ciao"
    assert c.client.calls[0]["messages"] == [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}]
    assert "tools" not in c.client.calls[0]


def test_claude_tool_loop_executes_and_returns_results(tmp_path):
    (tmp_path / "n.txt").write_text("segreto")
    box = ToolBox(tmp_path)
    fake = FakeClaude([
        NS(content=[text("[THINKING] Guardo."), use("t1", "read_file", {"path": str(tmp_path / "n.txt")})], stop_reason="tool_use"),
        NS(content=[text("Dice: segreto.")], stop_reason="end_turn")])
    seen = []
    out = ClaudeClient("k", "m", client=fake).chat("S", [], "leggi", toolbox=box, status=seen.append)
    assert out.startswith("[THINKING] Guardo.") and out.endswith("Dice: segreto.")
    assert seen and "read_file" in seen[0]
    sent = fake.calls[1]["messages"][-1]
    assert sent["role"] == "user" and sent["content"][0] == {"type": "tool_result", "tool_use_id": "t1", "content": "segreto"}
    assert fake.calls[0]["tools"]  # tools were offered


def test_claude_denied_tool_is_reported_back_not_executed(tmp_path):
    box = ToolBox(tmp_path, confirm=lambda *_: "deny")
    fake = FakeClaude([
        NS(content=[use("t1", "write_file", {"path": str(tmp_path / "x"), "content": "1"})], stop_reason="tool_use"),
        NS(content=[text("[SAD] Va bene, non lo faccio.")], stop_reason="end_turn")])
    ClaudeClient("k", "m", client=fake).chat("S", [], "scrivi", toolbox=box)
    assert fake.calls[1]["messages"][-1]["content"][0]["content"].startswith("NEGATO")
    assert not (tmp_path / "x").exists()


def test_claude_step_limit():
    loop = [NS(content=[use(f"t{i}", "get_active_window", {})], stop_reason="tool_use") for i in range(3)]
    box = ToolBox(".")
    box.t_get_active_window = lambda: "w"
    out = ClaudeClient("k", "m", max_steps=3, client=FakeClaude(loop)).chat("S", [], "x", toolbox=box)
    assert "fermata" in out


def test_claude_empty_reply_is_error():
    c = ClaudeClient("k", "m", client=FakeClaude([NS(content=[], stop_reason="end_turn")]))
    with pytest.raises(RuntimeError):
        c.chat("S", [], "x")


def test_gemini_circuit_breaker_stops_hammering_dead_quota():
    g, m = gemini({"a": RuntimeError("429 RESOURCE_EXHAUSTED")}, ["a"])
    with pytest.raises(RuntimeError):
        g.chat("S", [], "x")
    n = len(m.calls)
    with pytest.raises(RuntimeError, match="in pausa"):
        g.chat("S", [], "y")
    with pytest.raises(RuntimeError):
        g.classify("z")
    assert len(m.calls) == n                      # no network call while cooling down
    g.down_until = 0
    g.models = ["a"]
    m.behaviours["a"] = "ok"
    assert g.chat("S", [], "x") == "ok"           # recovers after the cooldown


def test_gemini_remembers_models_that_do_not_exist():
    g, m = gemini({"ghost": RuntimeError("404 NOT_FOUND model"), "b": "ok"}, ["ghost", "b"])
    assert g.chat("S", [], "1") == "ok" and g.chat("S", [], "2") == "ok"
    assert [c[0] for c in m.calls] == ["ghost", "b", "b"]


def test_gemini_retries_without_thinking_config_if_model_rejects_it():
    class M(FakeGenaiModels):
        def generate_content(self, model, contents, config):
            self.calls.append((model, contents, config))
            if config.thinking_config is not None:
                raise RuntimeError("400 Budget 0 is invalid: this model only works in thinking mode (thinking)")
            return NS(text="ok")
    fake = NS(models=M({}))
    g = GeminiClient("k", ["a"], "a", client=fake)
    assert g.chat("S", [], "x") == "ok"
    assert [c[2].thinking_config is None for c in fake.models.calls] == [False, False, True]


def test_gemini_3x_bare_400_on_budget_zero_falls_back_to_minimal_level():
    """Regression (real key): gemini-3.5-flash-lite answers a bare 400 INVALID_ARGUMENT to thinking_budget=0."""
    class M(FakeGenaiModels):
        def generate_content(self, model, contents, config):
            self.calls.append((model, contents, config))
            tc = config.thinking_config
            if tc is not None and tc.thinking_budget == 0:
                raise RuntimeError("400 INVALID_ARGUMENT. Request contains an invalid argument.")
            return NS(text="ciao")
    fake = NS(models=M({}))
    assert GeminiClient("k", ["a"], "a", client=fake).chat("S", [], "x") == "ciao"
    assert len(fake.models.calls) == 2 and fake.models.calls[1][2].thinking_config.thinking_level is not None


# ---- ClaudeCodeClient (the user's `claude` CLI login, no API key) -----------------------------------------------
class FakeToolbox:
    def __init__(self, out="ok"):
        self.calls, self.out = [], out

    def specs(self):
        return [{"name": "list_dir", "description": "Elenca.", "input_schema": {"properties": {"path": {}}}}]

    def describe(self, n, a):
        return f"{n} {a}"

    def call(self, n, a):
        self.calls.append((n, a))
        return self.out


def _cli(replies, tmp_path):
    from monika.llm import ClaudeCodeClient
    seen = []

    def runner(system, prompt):
        seen.append((system, prompt))
        return replies.pop(0)
    return ClaudeCodeClient("claude", tmp_path, runner=runner), seen


def test_cli_plain_reply_carries_persona_memory_and_history(tmp_path):
    c, seen = _cli(["[SMILE] Ciao Manlio!"], tmp_path)
    out = c.chat("SYS persona", [{"role": "user", "text": "ehi"}, {"role": "assistant", "text": "[SMILE] ciao"}], "come va?")
    assert out == "[SMILE] Ciao Manlio!"
    assert seen[0][0] == "SYS persona" and "Giocatore: ehi" in seen[0][1] and "Giocatore: come va?" in seen[0][1]


def test_cli_tool_loop_runs_tool_then_answers(tmp_path):
    c, seen = _cli(['Vediamo.\n```monika-tool\n{"name": "list_dir", "args": {"path": "C:/x"}}\n```', "[SMILE] Ci sono 3 file."], tmp_path)
    tb, status = FakeToolbox("a b c"), []
    out = c.chat("SYS", [], "cosa c'è in x?", toolbox=tb, status=status.append)
    assert tb.calls == [("list_dir", {"path": "C:/x"})] and status
    assert out.endswith("Ci sono 3 file.") and "[Risultato]\na b c" in seen[1][1]
    assert "monika-tool" in seen[0][0] and "list_dir" in seen[0][0]      # protocol + tool list reach the model


def test_cli_bad_tool_block_and_screenshot_file(tmp_path):
    import base64
    c, seen = _cli(['```monika-tool\n{"nome": 1}\n```', "[SERIOUS] ok"], tmp_path)
    assert c.chat("S", [], "x", toolbox=FakeToolbox()).endswith("ok") and "ERRORE" in seen[1][1]
    img = [{"type": "image", "source": {"data": base64.b64encode(b"JPG").decode()}}, {"type": "text", "text": "Schermo"}]
    assert "salvata in" in c._flatten(img) and list(tmp_path.glob("shot_*.jpg"))


def test_cli_stops_after_max_steps(tmp_path):
    from monika.llm import ClaudeCodeClient
    loop = '```monika-tool\n{"name": "list_dir", "args": {}}\n```'
    c = ClaudeCodeClient("claude", tmp_path, max_steps=3, runner=lambda s, p: loop)
    assert "troppi passaggi" in c.chat("S", [], "x", toolbox=FakeToolbox())


def test_cli_run_reports_auth_error(tmp_path, monkeypatch):
    import json, subprocess
    from monika.llm import ClaudeCodeClient
    monkeypatch.setattr(ClaudeCodeClient, "_online", staticmethod(lambda host="": True))   # no real network in unit tests
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 1, json.dumps({"is_error": True, "result": "Failed to authenticate"}), ""))
    with pytest.raises(RuntimeError, match="claude auth login"):
        ClaudeCodeClient("claude", tmp_path)._run("s", "p")


def test_claude_cli_glance_saves_the_image_for_read(tmp_path):
    from monika.llm import ClaudeCodeClient
    seen = []
    cli = ClaudeCodeClient("claude", tmp_path, runner=lambda s, p: (seen.append(p), "[SMILE] ok")[1])
    cli.chat("sys", [], "guarda", images=[b"\xff\xd8jpeg"])
    assert (tmp_path / "shot_glance0.jpg").read_bytes() == b"\xff\xd8jpeg" and "shot_glance0.jpg" in seen[0]


def test_claude_cli_fails_fast_when_offline(tmp_path, monkeypatch):
    import socket
    import time
    from monika.llm import ClaudeCodeClient
    def no_net(*a, **k):
        raise OSError("unreachable")
    monkeypatch.setattr(socket, "create_connection", no_net)
    for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(k, raising=False)
    t = time.time()
    with pytest.raises(RuntimeError, match="connessione"):
        ClaudeCodeClient("claude-che-non-esiste", tmp_path)._run("s", "p")        # never even tries to start the CLI
    assert time.time() - t < 2


def test_online_check_retries_once_before_giving_up(monkeypatch):
    import socket
    from monika.llm import ClaudeCodeClient
    calls = []
    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("blip")
        class C:
            def close(self): pass
        return C()
    monkeypatch.setattr(socket, "create_connection", flaky)
    for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(k, raising=False)
    assert ClaudeCodeClient._online() is True and len(calls) == 2
