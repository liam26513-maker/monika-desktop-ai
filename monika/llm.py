"""LLM backends. Both take the same shared-memory history and return plain text (tag + prose)."""
from __future__ import annotations

import time
from typing import Callable

CLASSIFIER_PROMPT = (
    "Classifica il messaggio di un utente a un'assistente desktop. Rispondi con UNA sola parola:\n"
    "HEAVY se serve ragionamento approfondito, programmazione, analisi, azioni sul PC (aprire app, file, schermo, comandi) "
    "o documenti lunghi.\nLIGHT se è conversazione leggera, compagnia, battute, saluti, domande semplici o opinioni.\n\n"
    "Messaggio: {text}"
)


class GeminiClient:
    """Free-tier Gemini. Walks `models` in order if one is unavailable or out of quota."""
    name = "gemini"

    def __init__(self, api_key: str, models: list[str], classifier_model: str, max_tokens: int = 700,
                 temperature: float = 0.9, client=None):
        from google import genai
        self._genai_types = __import__("google.genai.types", fromlist=["types"])
        self.client = client or genai.Client(api_key=api_key)
        self.models, self.classifier_model = models, classifier_model
        self.max_tokens, self.temperature = max_tokens, temperature
        self.bad: set[str] = set()      # models that answered 404: never ask again this session
        self.down_until = 0.0           # circuit breaker: free quota is tiny, don't hammer it when it's gone
        self.cooldown = 120.0

    def _config(self, system: str | None, max_tokens: int, temperature: float, thinking: "bool | str" = True):
        t = self._genai_types
        kw = dict(max_output_tokens=max_tokens, temperature=temperature)
        if system:
            kw["system_instruction"] = system
        if thinking == "minimal":   # 3.x models reject budget 0 but accept a level
            kw["thinking_config"] = t.ThinkingConfig(thinking_level="minimal")
        elif thinking:  # no hidden "thinking" tokens eating the small output budget on 2.5 models
            kw["thinking_config"] = t.ThinkingConfig(thinking_budget=0)
        return t.GenerateContentConfig(**kw)

    def _generate(self, models: list[str], contents, make_config) -> str:
        if time.time() < self.down_until:
            raise RuntimeError("Gemini in pausa (quota esaurita o rete assente): riprovo tra poco")
        last: Exception | None = None
        for m in models:
            if m in self.bad:
                continue
            for thinking in (True, "minimal", False):
                try:
                    r = self.client.models.generate_content(model=m, contents=contents, config=make_config(thinking))
                    text = (r.text or "").strip()
                    if text:
                        return text
                    last = RuntimeError(f"{m}: risposta vuota")
                except Exception as e:  # noqa: BLE001 - quota/404/503: try the next model
                    last, msg = e, str(e).lower()
                    if thinking and ("thinking" in msg or "invalid_argument" in msg):
                        continue        # this model rejects that thinking setting (3.x answers a bare 400): try the next one
                    if "404" in msg or "not found" in msg:
                        self.bad.add(m)
                break
        self.down_until = time.time() + self.cooldown
        raise RuntimeError(f"Gemini non disponibile: {last}")

    def chat(self, system: str, history: list[dict], user_text: str, images: list[bytes] | None = None,
             audio: list[bytes] | None = None, **_) -> str:
        t = self._genai_types
        contents = [t.Content(role="user" if m["role"] == "user" else "model", parts=[t.Part(text=m["text"])])
                    for m in history]
        parts = [t.Part.from_bytes(data=i, mime_type="image/jpeg") for i in images or []]
        parts += [t.Part.from_bytes(data=a, mime_type="audio/wav") for a in audio or []] + [t.Part(text=user_text)]
        contents.append(t.Content(role="user", parts=parts))
        return self._generate(self.models, contents,
                              lambda th: self._config(system, self.max_tokens, self.temperature, th))

    def classify(self, text: str) -> str:
        out = self._generate([self.classifier_model, *self.models], CLASSIFIER_PROMPT.format(text=text[:600]),
                             lambda th: self._config(None, 8, 0.0, th))
        return "heavy" if "HEAVY" in out.upper() else "light"


class ClaudeClient:
    """Claude with a tool-use loop for PC control and vision."""
    name = "claude"

    def __init__(self, api_key: str, model: str, max_tokens: int = 2500, max_steps: int = 14, client=None):
        import anthropic
        self.client = client or anthropic.Anthropic(api_key=api_key)
        self.model, self.max_tokens, self.max_steps = model, max_tokens, max_steps

    def chat(self, system: str, history: list[dict], user_text: str, toolbox=None,
             status: Callable[[str], None] | None = None, images: list[bytes] | None = None, **_) -> str:
        import base64
        messages = [{"role": m["role"], "content": m["text"]} for m in history]
        imgs = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(i).decode()}} for i in images or []]
        messages.append({"role": "user", "content": imgs + [{"type": "text", "text": user_text}] if imgs else user_text})
        tools = toolbox.specs() if toolbox else []
        text_parts: list[str] = []
        for _step in range(self.max_steps):
            kw = dict(model=self.model, max_tokens=self.max_tokens, system=system, messages=messages)
            if tools:
                kw["tools"] = tools
            resp = self.client.messages.create(**kw)
            blocks = list(resp.content)
            turn_text = "".join(b.text for b in blocks if b.type == "text").strip()
            uses = [b for b in blocks if b.type == "tool_use"]
            if not uses or toolbox is None:
                if resp.stop_reason == "max_tokens" and turn_text:
                    turn_text += " …"
                text_parts.append(turn_text)
                break
            if turn_text:
                text_parts.append(turn_text)
            messages.append({"role": "assistant", "content": [
                {"type": "text", "text": b.text} if b.type == "text" else
                {"type": "tool_use", "id": b.id, "name": b.name, "input": b.input}
                for b in blocks if b.type in ("text", "tool_use")]})
            results = []
            for u in uses:
                if status:
                    status(toolbox.describe(u.name, u.input))
                out = toolbox.call(u.name, dict(u.input))
                results.append({"type": "tool_result", "tool_use_id": u.id, "content": out})
            messages.append({"role": "user", "content": results})
        else:
            text_parts.append("[CONCERNED] Mi sono fermata dopo troppi passaggi: dimmi se vuoi che continui.")
        # keep the first tag (opening of the whole reply); the last text is the conclusion
        joined = "\n".join(p for p in text_parts if p).strip()
        if not joined:
            raise RuntimeError("Claude ha restituito una risposta vuota")
        return joined


TOOL_PROTOCOL = """
STRUMENTI (protocollo di questa modalità)
Per agire sul PC rispondi con SOLO un blocco, senza altro testo, in questo formato esatto (uno strumento per volta):
```monika-tool
{{"name": "<strumento>", "args": {{...}}}}
```
Riceverai il risultato e potrai continuare. Quando hai finito (o non serve nessuno strumento) rispondi normalmente, come Monika.
Gli screenshot arrivano come file immagine: leggilo con lo strumento Read. Strumenti disponibili:
{tools}
"""


class ClaudeCodeClient:
    """Claude through the user's own `claude` CLI login (their subscription, no API key). Same persona/memory/tools
    as ClaudeClient: PC tools are driven with a tiny text protocol so the GUI confirmation dialogs stay in charge."""
    name = "claude"
    _TOOL_RE = None

    def __init__(self, exe: str, workdir, model: str | None = None, max_steps: int = 14, timeout: int = 100, runner=None):
        import re
        from pathlib import Path
        self.exe, self.workdir, self.model = exe, Path(workdir), model
        self.max_steps, self.timeout, self.runner = max_steps, timeout, runner or self._run
        self._TOOL_RE = re.compile(r"```monika-tool\s*(\{.*?\})\s*```", re.S)
        self.workdir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _online(host: str = "api.anthropic.com") -> bool:
        """Quick reachability check, so a dead network fails in seconds instead of after the CLI's long retries.
        shortcut: skipped when a proxy is configured (a direct connection may be blocked on purpose)."""
        import os
        import socket
        if any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")):
            return True
        for _ in range(2):   # one lost packet or DNS hiccup must not block Claude when the network is fine
            try:
                socket.create_connection((host, 443), timeout=4).close()
                return True
            except OSError:
                continue
        return False

    def _run(self, system: str, prompt: str) -> str:
        import os
        import subprocess
        import sys
        if not self._online():
            raise RuntimeError("Claude non è raggiungibile: sembra che manchi la connessione a internet.")
        argv = [self.exe, "-p", "--restricted", "--strict-mcp-config", "--tools", "Read", "--allowedTools", "Read",
                "--no-session-persistence", "--output-format", "json", "--system-prompt", system]
        if self.model:
            argv += ["--model", self.model]
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}   # force the subscription login
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            r = subprocess.run(argv, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=str(self.workdir), env=env, timeout=self.timeout, creationflags=flags)
        except subprocess.TimeoutExpired:
            raise RuntimeError("Claude (CLI) non ha risposto in tempo") from None
        import json
        try:
            data = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise RuntimeError((r.stderr or r.stdout or "risposta non valida dalla CLI di Claude").strip()[:300]) from None
        if data.get("is_error"):
            msg = str(data.get("result", "errore"))
            if "authenticate" in msg.lower() or "login" in msg.lower():
                msg += " — esegui 'claude auth login' in un terminale e riprova."
            raise RuntimeError(msg[:300])
        return str(data.get("result", "")).strip()

    @staticmethod
    def _tool_list(toolbox) -> str:
        return "\n".join(f"- {t['name']}: {t['description']} Parametri: {list(t['input_schema']['properties']) or 'nessuno'}"
                         for t in toolbox.specs())

    def _flatten(self, out):
        """Tool result -> text. Images are saved to a file the model can open with Read."""
        if isinstance(out, list):
            import base64
            import time
            parts = []
            for b in out:
                if b.get("type") == "image":
                    f = self.workdir / f"shot_{int(time.time() * 1000)}.jpg"
                    f.write_bytes(base64.b64decode(b["source"]["data"]))
                    parts.append(f"[immagine salvata in {f}: aprila con Read]")
                else:
                    parts.append(b.get("text", ""))
            return " ".join(parts)
        return str(out)

    def chat(self, system: str, history: list[dict], user_text: str, toolbox=None,
             status: Callable[[str], None] | None = None, images: list[bytes] | None = None, **_) -> str:
        import json
        for old in self.workdir.glob("shot_*.jpg"):     # don't pile up screenshots
            try:
                old.unlink()
            except OSError:
                pass
        for n, data in enumerate(images or []):
            f = self.workdir / f"shot_glance{n}.jpg"
            f.write_bytes(data)
            user_text += f"\n[immagine dello schermo salvata in {f}: aprila con Read]"
        sysmsg = system + (TOOL_PROTOCOL.format(tools=self._tool_list(toolbox)) if toolbox else "")
        convo = "\n".join(f"{'Giocatore' if m['role'] == 'user' else 'Monika'}: {m['text']}" for m in history)
        prompt = (f"<conversazione_precedente>\n{convo}\n</conversazione_precedente>\n\n" if convo else "") + \
                 f"Giocatore: {user_text}\n\nRispondi ora come Monika."
        texts: list[str] = []
        for _step in range(self.max_steps):
            reply = self.runner(sysmsg, prompt)
            m = self._TOOL_RE.search(reply) if toolbox else None
            if not m:
                texts.append(reply)
                break
            pre = reply[:m.start()].strip()
            if pre:
                texts.append(pre)
            try:
                call = json.loads(m.group(1))
                name, args = call["name"], dict(call.get("args") or {})
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                result = f"ERRORE: blocco strumento non valido ({e})"
                name, args = "?", {}
            else:
                if status:
                    status(toolbox.describe(name, args))
                result = self._flatten(toolbox.call(name, args))
            prompt += (f"\n\n[Monika ha usato lo strumento {name} {json.dumps(args, ensure_ascii=False)[:300]}]"
                       f"\n[Risultato]\n{result[:6000]}\n\nContinua come Monika.")
        else:
            texts.append("[CONCERNED] Mi sono fermata dopo troppi passaggi: dimmi se vuoi che continui.")
        joined = "\n".join(p for p in texts if p).strip()
        if not joined:
            raise RuntimeError("Claude ha restituito una risposta vuota")
        return joined
