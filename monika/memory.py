"""Shared memory: one JSON file read by both LLM backends, so Monika keeps the thread across engines."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

_TAG = re.compile(r"^\[[A-Z]+\]\s*")
_WORD = re.compile(r"[a-zàèéìòù0-9]{3,}")
# "Il Giocatore si chiama Manlio", "Si chiama Manlio", "Mi chiamo Manlio", "Il suo nome è Manlio" (not "il gatto si chiama Briciola")
_NAME = re.compile(r"^(?i:(?:il giocatore|l'utente|il proprietario)?\s*(?:si chiama|mi chiamo|è chiamato|il suo nome è|nome:))\s*([A-ZÀ-Ý][\w'’-]*)")


def _stems(text: str) -> set[str]:
    """Crude Italian-friendly stems (first 5 letters) so 'gatto'/'gatti' match."""
    return {w[:5] for w in _WORD.findall(text.lower())}


from .textproc import strip_stray_backslashes


class Memory:
    def __init__(self, path: Path, history_turns: int = 24, max_facts: int = 0, vault: Path | None = None):
        """max_facts=0 means unlimited. vault: a folder of plain Markdown (open it with Obsidian): Fatti.md holds the
        facts (edit/delete lines freely, she picks the changes up), Conversazioni/<date>.md is the full chat log."""
        self.path = Path(path)
        self.vault = Path(vault) if vault else None
        self._vault_mtime = None
        self.history_turns = history_turns
        self.max_facts = max_facts
        self._lock = threading.RLock()
        self.messages: list[dict] = []
        self.facts: list[dict] = []
        self._load()
        if self.vault:
            if self._facts_file.exists():
                self._sync_vault()
            else:
                self._write_facts()   # first run with a vault: seed it from memory.json

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.messages = [m for m in data.get("messages", []) if m.get("role") in ("user", "assistant") and m.get("text")]
            self.facts = [f for f in data.get("facts", []) if f.get("text")]
        except (OSError, json.JSONDecodeError):
            self.messages, self.facts = [], []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"messages": self.messages[-400:], "facts": self.facts}, indent=1, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: a crash can't leave a half-written memory

    # ---- Markdown vault ---------------------------------------------------------------------------
    @property
    def _facts_file(self) -> Path:
        return self.vault / "Fatti.md"

    def _write_facts(self) -> None:
        self.vault.mkdir(parents=True, exist_ok=True)
        body = "# Cosa ricorda Monika\n\nUn fatto per riga, che inizia con '- '. Puoi modificare o cancellare le righe.\n\n"
        body += "".join(f"- {f['text']}\n" for f in self.facts)
        tmp = self._facts_file.with_suffix(".tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, self._facts_file)
        self._vault_mtime = self._facts_file.stat().st_mtime_ns

    def _sync_vault(self) -> None:
        """Pick up edits made outside (Obsidian): the file is the source of truth for facts."""
        if not self.vault or not self._facts_file.exists():
            return
        m = self._facts_file.stat().st_mtime_ns
        if m == self._vault_mtime:
            return
        old = {f["text"]: f["ts"] for f in self.facts}
        lines = [ln[2:].strip() for ln in self._facts_file.read_text(encoding="utf-8-sig").splitlines() if ln.startswith("- ")]
        self.facts = [{"text": t, "ts": old.get(t, int(time.time()))} for t in lines if t]
        self._vault_mtime = m
        self._save()

    def _log(self, role: str, text: str, engine: str) -> None:
        if not self.vault:
            return
        now = datetime.now()
        d = self.vault / "Conversazioni"
        d.mkdir(parents=True, exist_ok=True)
        who = "Giocatore" if role == "user" else f"Monika ({engine})" if engine else "Monika"
        clean = _TAG.sub("", text)
        with (d / f"{now:%Y-%m-%d}.md").open("a", encoding="utf-8") as f:
            f.write(f"**{who}** {now:%H:%M}: {clean}\n\n")

    def add_message(self, role: str, text: str, engine: str = "") -> None:
        with self._lock:
            self.messages.append({"role": role, "text": text, "engine": engine, "ts": int(time.time())})
            self._save()
            try:
                self._log(role, text, engine)
            except OSError:
                pass   # the vault is a mirror: never let it break the chat

    def add_fact(self, text: str) -> bool:
        text = text.strip()
        text = " ".join(text.split())   # one line: the vault stores one fact per line
        with self._lock:
            self._sync_vault()
            if not text or any(f["text"].lower() == text.lower() for f in self.facts):
                return False
            self.facts.append({"text": text, "ts": int(time.time())})
            if self.max_facts > 0:
                self.facts = self.facts[-self.max_facts:]
            self._save()
            if self.vault:
                self._write_facts()
            return True

    def fact_texts(self) -> list[str]:
        with self._lock:
            self._sync_vault()
            return [f["text"] for f in self.facts]

    def player_name(self) -> str | None:
        """The player's first name if a fact states it (so she says 'Manlio', not 'Giocatore')."""
        for f in self.fact_texts():
            if m := _NAME.match(f.strip()):
                return m.group(1)
        return None

    def relevant_facts(self, query: str, k: int = 40, recent: int = 15) -> list[str]:
        """The facts worth putting in the prompt: the most relevant to `query` plus the latest ones (never thousands)."""
        facts = self.fact_texts()
        if len(facts) <= k + recent:
            return facts
        q = _stems(query)
        scored = sorted(((len(q & _stems(t)), i) for i, t in enumerate(facts)), reverse=True)
        keep = {i for sc, i in scored[:k] if sc > 0} | set(range(len(facts) - recent, len(facts)))
        return [facts[i] for i in sorted(keep)]

    def history(self) -> list[dict]:
        """Last N turns as strictly alternating user/assistant messages starting with 'user'."""
        with self._lock:
            recent = self.messages[-self.history_turns * 2:]
        out: list[dict] = []
        for m in recent:
            m = {**m, "text": strip_stray_backslashes(m["text"])}   # old replies carry stray "\\": do not let her imitate them
            if out and out[-1]["role"] == m["role"]:
                out[-1] = {"role": m["role"], "text": out[-1]["text"] + "\n" + m["text"]}
            else:
                out.append({"role": m["role"], "text": m["text"]})
        while out and out[0]["role"] != "user":
            out.pop(0)
        return out

    def clear(self) -> None:
        with self._lock:
            self.messages, self.facts = [], []
            self._save()
            if self.vault:
                self._write_facts()   # conversation logs stay: they are the user's archive
