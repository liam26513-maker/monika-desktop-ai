"""Dual-engine router: Tranquilla -> Gemini, Intelligente -> Claude, Auto -> classify the intent."""
from __future__ import annotations

import re
from dataclasses import dataclass

MODES = ("auto", "calm", "smart")
MODE_LABELS = {"auto": "Auto", "calm": "Tranquilla", "smart": "Intelligente"}

# Anything that needs hands, eyes, files or real reasoning goes to Claude.
_HEAVY = re.compile(
    r"\b(apri|aprimi|avvia|lancia|chiudi|installa|disinstalla|scarica|cerca nel pc|cartella|cartelle|file|files|documento|"
    r"desktop|schermo|screenshot|schermata|finestra|guarda cosa|cosa vedi|leggi lo|clicca|digita|scrivi nel|premi|"
    r"codice|codice|script|programma|funzione|classe|bug|errore|debug|compila|python|javascript|typescript|java|c\+\+|rust|"
    r"html|css|sql|git|github|terminale|powershell|cmd|comando|regex|api|json|csv|excel|pdf|"
    r"sposta|rinomina|elimina|cancella|copia|crea (?:un |una |il |la )?(?:file|cartella|script|programma)|"
    r"analizza|spiega(?:mi)? (?:come funziona|nel dettaglio)|confronta|calcola|dimostra|ottimizza|refactor|"
    r"traduci (?:questo|il testo)|riassumi|riepiloga|pianifica|strategia|architettura|progetta)\b", re.I)
_CODE_HINT = re.compile(r"```|def \w+\(|class \w+|import \w+|=>|#include|</?\w+>|[A-Za-z]:\\|\w+\.(py|js|ts|exe|txt|docx|xlsx|pdf)\b")
# short follow-ups to an action Claude just did ("sì, fallo") must stay with Claude, which has the context and the tools
_CONFIRM = re.compile(r"^\s*(s[iì]|no|ok|okay|fallo|fai pure|vai|procedi|continua|certo|perfetto|esatto|annulla|ferma|"
                      r"basta|grazie|va bene|conferma|negativo)\b.{0,40}$", re.I | re.S)
_LIGHT = re.compile(
    r"^\s*(ciao|ehi|hey|buongiorno|buonasera|buonanotte|salve|come stai|come va|che fai|che dici|tutto bene|grazie|ok|okay|"
    r"bene|male|haha|ahah|lol|sei (?:qui|sveglia)|raccontami|dimmi una battuta|battuta|barzelletta|mi annoio|sono (?:stanco|"
    r"triste|felice|contento|annoiato)|ti voglio bene|buon (?:lavoro|appetito)|a dopo|ci sentiamo)\b", re.I)


def classify_heuristic(text: str) -> str | None:
    """'heavy' | 'light' | None (undecided -> ask the small classifier)."""
    t = text.strip()
    if _CODE_HINT.search(t) or _HEAVY.search(t):
        return "heavy"
    if len(t) > 400:
        return "heavy"
    if _LIGHT.match(t) and len(t) < 90:
        return "light"
    if len(t) < 25 and "?" not in t:
        return "light"
    return None


@dataclass
class Route:
    engine: str            # "gemini" | "claude"
    reason: str
    notice: str = ""       # set when we had to deviate from the requested engine


class Router:
    def __init__(self, gemini=None, claude=None):
        self.gemini, self.claude = gemini, claude

    def choose(self, text: str, mode: str, sticky: str | None = None) -> Route:
        if not (self.gemini or self.claude):
            raise RuntimeError("Nessun motore configurato: aggiungi GEMINI_API_KEY e/o ANTHROPIC_API_KEY nel file .env")
        if mode == "calm":
            want, why = "gemini", "modalità Tranquilla"
        elif mode == "smart":
            want, why = "claude", "modalità Intelligente"
        else:
            want, why = self._auto(text, sticky)
        return self._available(want, why)

    def _auto(self, text: str, sticky: str | None = None) -> tuple[str, str]:
        verdict = classify_heuristic(text)
        if sticky == "claude" and (verdict is None or _CONFIRM.match(text)):
            return "claude", "auto: prosegue con Claude (follow-up)"
        src = "euristica"
        if verdict is None and self.gemini is not None:
            try:
                verdict, src = self.gemini.classify(text), "classificatore Gemini"
            except Exception:  # noqa: BLE001 - classifier is best-effort; fall through to length rule
                verdict = None
        if verdict is None:
            verdict, src = ("heavy" if len(text) > 160 else "light"), "lunghezza"
        return ("claude" if verdict == "heavy" else "gemini"), f"auto: {verdict} ({src})"

    def _available(self, want: str, why: str) -> Route:
        have = {"gemini": self.gemini, "claude": self.claude}
        if have[want] is not None:
            return Route(want, why)
        other = "claude" if want == "gemini" else "gemini"
        return Route(other, why, notice=f"{want} non è configurato (manca la chiave API): uso {other}.")

    def other(self, engine: str) -> str | None:
        o = "claude" if engine == "gemini" else "gemini"
        return o if {"gemini": self.gemini, "claude": self.claude}[o] is not None else None
