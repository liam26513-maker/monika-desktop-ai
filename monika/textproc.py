"""Text handling shared by UI, TTS and the assistant: reply parsing, speech cleaning, code extraction."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .senses import parse_kinds
from .sprite_recipe import normalize_accessories, normalize_outfit, normalize_tag

_TAG_RE = re.compile(r"\[([A-Za-z_ ]{3,20})\]")
_LEADING_TAG_RE = re.compile(r"^\s*\[([A-Za-z_ ]{3,20})\]\s*")
_REMEMBER_RE = re.compile(r"\[\[\s*REMEMBER\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_OUTFIT_RE = re.compile(r"\[\[\s*OUTFIT\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_ACC_RE = re.compile(r"\[\[\s*ACC\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_MAP_RE = re.compile(r"\[\[\s*MAP\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_BOARD_RE = re.compile(r"\[\[\s*BOARD\s*:\s*(.*?)\s*\]\]", re.S | re.I)   # empty = wipe the board
_MAPSET_RE = re.compile(r"\[\[\s*MAPSET\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_SENSE_RE = re.compile(r"\[\[\s*SENSE\s*:\s*(.+?)\s*\]\]", re.S | re.I)
_PDF_RE = re.compile(r"\[\[\s*PDF\s*:\s*(mappa|lavagna)\s*(?:,\s*(email|mail|whatsapp))?\s*\]\]", re.I)
_PHONE_RE = re.compile(r"\[\[\s*PHONE\s*:\s*(on|off)\s*\]\]", re.I)
_CODE_BLOCK_RE = re.compile(r"```([\w+#-]*)\n?(.*?)```", re.S)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s\"'<>|]{12,}")
_UNIX_PATH_RE = re.compile(r"(?<![\w:/])/(?:[\w.\-]+/){2,}[\w.\-]*")
_URL_RE = re.compile(r"https?://\S+")
_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]")


def strip_stray_backslashes(text: str) -> str:
    """A model sometimes ends lines with a lone backslash (copied from a prompt typo): drop it, but never inside code fences."""
    parts = (text or "").split("```")
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"[ \t]*\\+[ \t]*(?=\n|$)", "", parts[i])
    return "```".join(parts)


@dataclass
class Reply:
    tag: str = "SMILE"
    text: str = ""                 # prose shown in the bubble (no tags, code replaced by a note)
    raw: str = ""                  # full model text without tag/directives (code included)
    memories: list[str] = field(default_factory=list)
    code_blocks: list[tuple[str, str]] = field(default_factory=list)  # (language, code)
    engine: str = ""
    notice: str = ""
    accessories: list[str] | None = None   # [[ACC: a, b]] (the full set she wears now; [] = none; None = unchanged)
    outfit: str | None = None       # clothes she chose with [[OUTFIT: name]] (validated; None = unchanged)
    map: list[str] = field(default_factory=list)   # [[MAP: ...]] lines to append to the study map
    mapset: str | None = None       # [[MAPSET: ...]] the whole map rewritten
    board: str | None = None        # [[BOARD: ...]] new chalkboard content
    pdf: list[tuple[str, str]] = field(default_factory=list)   # [[PDF: mappa|lavagna(, email)]] (what, "" | "email" | "whatsapp")
    phone: bool | None = None       # [[PHONE: on/off]] she moves to the phone (True), or back to the PC (False)
    sense: list[str] = field(default_factory=list)   # [[SENSE: ...]] what she wants to see/hear now
    moods: list[tuple[float, str]] = field(default_factory=list)   # later expression tags: (position 0-1, tag)


# she sometimes writes a hidden directive with single brackets, "[ACC: x]": same thing, never to be shown
_SINGLE_RE = re.compile(r"(?<!\[)\[\s*(REMEMBER|OUTFIT|ACC|MAPSET|MAP|BOARD|PDF|PHONE|SENSE)\s*:([^\[\]]*)\](?!\])", re.I)
_SILENT_RE = re.compile(r"\[\s*SILENT\s*\]", re.I)


def _fix(raw: str) -> str:
    return _SINGLE_RE.sub(lambda m: f"[[{m[1]}:{m[2]}]]", raw)


def is_silent(raw: str) -> bool:
    """True when the model chose to say nothing, even with directive tags around [SILENT]."""
    t = _SILENT_RE.sub("SILENT", _fix(raw or ""))
    t = re.sub(r"\[\[.*?\]\]", "", t, flags=re.S)
    return t.strip().upper().startswith("SILENT")


def parse_reply(raw: str) -> Reply:
    """Split a model answer into expression tag, hidden memory directives, prose and code."""
    raw = _SILENT_RE.sub("", _fix(strip_stray_backslashes(raw or "")))
    memories = [m.strip() for m in _REMEMBER_RE.findall(raw)]
    body = _REMEMBER_RE.sub("", raw)
    mapset = next(iter(m.strip() for m in reversed(_MAPSET_RE.findall(body))), None)
    body = _MAPSET_RE.sub("", body)
    maps = [m.strip() for m in _MAP_RE.findall(body)]
    board = next(iter(b.strip() for b in reversed(_BOARD_RE.findall(body))), None)
    body = _BOARD_RE.sub("", _MAP_RE.sub("", body))
    pdf = [(w.lower(), ("email" if e.lower() == "mail" else e.lower())) for w, e in _PDF_RE.findall(body)]
    body = _PDF_RE.sub("", body)
    phone = next((m.lower() == "on" for m in reversed(_PHONE_RE.findall(body))), None)
    body = _PHONE_RE.sub("", body)
    sense = parse_kinds(",".join(_SENSE_RE.findall(body)))
    body = _SENSE_RE.sub("", body)
    outfit = next((o for o in map(normalize_outfit, _OUTFIT_RE.findall(body)) if o), None)
    body = _OUTFIT_RE.sub("", body)
    acc = next((a for a in map(normalize_accessories, _ACC_RE.findall(body)) if a is not None), None)
    body = _ACC_RE.sub("", body)
    m = _LEADING_TAG_RE.match(body)
    tag = normalize_tag(m.group(1)) if m else "SMILE"
    if m:
        body = body[m.end():]
    # the user must never see tags, even when a model repeats one mid-sentence
    known = _known_tag_keys()
    pieces, moods, last, length = [], [], 0, 0
    for mm in _TAG_RE.finditer(body):
        if mm.group(1).strip().upper().replace(" ", "_") not in known:
            continue
        pieces.append(body[last:mm.start()])
        length, last = length + len(pieces[-1]), mm.end()
        moods.append((length, normalize_tag(mm.group(1))))
    body = "".join(pieces) + body[last:]
    moods = [(pos / max(1, len(body)), t) for pos, t in moods]
    body = body.strip()
    blocks = [(lang, code.strip("\n")) for lang, code in _CODE_BLOCK_RE.findall(body)]
    shown = _CODE_BLOCK_RE.sub(lambda mm: _code_note(mm.group(2)), body)
    shown = re.sub(r"\n{3,}", "\n\n", shown).strip()
    return Reply(tag=tag, text=shown, raw=body, memories=memories, code_blocks=blocks, outfit=outfit, accessories=acc, map=maps, mapset=mapset, board=board, pdf=pdf, sense=sense, moods=moods, phone=phone)


def _known_tag_keys() -> set[str]:
    from .sprite_recipe import ALIASES, EXPRESSIONS
    return set(ALIASES) | set(EXPRESSIONS)


def _code_note(code: str) -> str:
    n = len([l for l in code.strip("\n").splitlines()])
    return f"⟨codice di {n} righe: l'ho copiato negli appunti⟩"


def clean_for_speech(text: str, max_chars: int = 420) -> str:
    """Make a reply speakable: no tags, code, long paths, URLs or markdown; capped at a sentence end."""
    t = _PDF_RE.sub("", _PHONE_RE.sub("", _SENSE_RE.sub("", text or "")))
    t = _BOARD_RE.sub("", _MAP_RE.sub("", _MAPSET_RE.sub("", _ACC_RE.sub("", _OUTFIT_RE.sub("", _REMEMBER_RE.sub("", t))))))
    t = _CODE_BLOCK_RE.sub(" ", t)
    t = _INLINE_CODE_RE.sub(r"\1", t)
    t = _TAG_RE.sub(" ", t)
    t = _URL_RE.sub(" un link ", t)
    t = _WIN_PATH_RE.sub(" un percorso ", t)
    t = _UNIX_PATH_RE.sub(" un percorso ", t)
    t = re.sub(r"⟨[^⟩]*⟩", " ", t)
    t = re.sub(r"[*_#>~|]+", " ", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = _EMOJI_RE.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > max_chars:
        cut = t[:max_chars]
        end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("… "))
        t = cut[: end + 1] if end > max_chars * 0.4 else cut.rsplit(" ", 1)[0] + "…"
    return t
