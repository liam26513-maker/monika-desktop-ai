"""Shared memory: one JSON file read by both LLM backends, so Monika keeps the thread across engines."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path


class Memory:
    def __init__(self, path: Path, history_turns: int = 24, max_facts: int = 80):
        self.path = Path(path)
        self.history_turns = history_turns
        self.max_facts = max_facts
        self._lock = threading.RLock()
        self.messages: list[dict] = []
        self.facts: list[dict] = []
        self._load()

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

    def add_message(self, role: str, text: str, engine: str = "") -> None:
        with self._lock:
            self.messages.append({"role": role, "text": text, "engine": engine, "ts": int(time.time())})
            self._save()

    def add_fact(self, text: str) -> bool:
        text = text.strip()
        with self._lock:
            if not text or any(f["text"].lower() == text.lower() for f in self.facts):
                return False
            self.facts.append({"text": text, "ts": int(time.time())})
            self.facts = self.facts[-self.max_facts:]
            self._save()
            return True

    def fact_texts(self) -> list[str]:
        with self._lock:
            return [f["text"] for f in self.facts]

    def history(self) -> list[dict]:
        """Last N turns as strictly alternating user/assistant messages starting with 'user'."""
        with self._lock:
            recent = self.messages[-self.history_turns * 2:]
        out: list[dict] = []
        for m in recent:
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
