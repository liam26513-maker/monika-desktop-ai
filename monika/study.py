"""Study mode: notice (from the title of the front window, locally) that the player is studying, offer help,
then keep a Markdown topic map on disk and a chalkboard. Pure logic here; the staging lives in ui.py."""
from __future__ import annotations

import re
import time
from pathlib import Path

DEFAULTS = {"enabled": True, "check_s": 20, "hits": 3, "cooldown_min": 60, "declined_cooldown_min": 240, "scale": 1.3}

# Words in a window title that suggest studying (matched locally; the title only leaves the PC if the player accepts).
_STUDY_RE = re.compile(r"\b(appunti|dispense?|lezione|lezioni|esame|esami|riassunt\w*|ripasso|capitolo|studiare|università|"
                       r"universita|khan academy|skuola|studenti\.it|treccani|wikipedia|zanichelli|quiz|flashcard|anki|"
                       r"lecture|syllabus|homework|textbook|coursera|udemy|edx)\b", re.I)
_BROWSER_TAIL = re.compile(r"\s+[-–—]\s+(Google Chrome|Microsoft\s*Edge|Mozilla Firefox|Brave|Opera|Word|PowerPoint|OneNote|Adobe.*)$", re.I)

TEACHER_OUTFIT = "blackdress"
TEACHER_ACC = ("briaryoung_earrings_pearls",)
OFFER = "[SMILE] Mi sembra che tu stia studiando{what}. Vuoi che ti aiuti io, {n}? Faccio la professoressa: ti spiego a piccoli passi e ti preparo mappa e lavagna."
ACCEPT_PROMPT = ("(studio: il Giocatore ha accettato il tuo aiuto nello studio. Argomento probabile, dal titolo della finestra: «{topic}». "
                 "Presentati brevemente come professoressa, apri la mappa con [[MAP: ...]] (titolo e primi punti) e comincia la prima "
                 "spiegazione. Se l'argomento ti sembra sbagliato chiedilo.)")

FREE_TOPIC = "Studio libero"
FREE_PROMPT = ("(studio: il Giocatore vuole studiare con te ma non hai ancora l'argomento. Presentati come professoressa e chiedigli "
               "cosa vuole studiare; quando lo sai apri la mappa con [[MAP: ...]].)")

STUDY_ADDENDUM = """
MODALITÀ STUDIO (sei la professoressa Monika): stai aiutando il Giocatore a studiare «{topic}». Spiega a piccoli passi, in 2-4 frasi \
parlate per volta, con esempi concreti; ogni tanto fai una domanda di verifica e aspetta la risposta. Hai due strumenti, invisibili \
al Giocatore, da mettere su righe a sé:
- `[[MAP: markdown]]` AGGIUNGE righe alla mappa dell'argomento (file Markdown aperto accanto a te): titoli `##`, elenchi con `-`, \
parole chiave in **grassetto**. Aggiornala mentre spieghi, in forma di schema: niente paragrafi lunghi.
- `[[MAPSET: markdown]]` RISCRIVE tutta la mappa (per correggerla, riordinarla, accorciarla o su richiesta del Giocatore).
- `[[BOARD: testo]]` SOSTITUISCE il contenuto della lavagna (`[[BOARD:]]` vuoto la cancella), solo quando serve a spiegare meglio (formula, calcolo passo-passo, \
diagramma in ASCII, tabella, esempio da scrivere): testo semplice, righe brevi.
Nella mappa scrivi solo ciò che vedi e sai davvero: mai note tipo "da completare" o "scorri in giù"; se una parte dello schermo è tagliata, dillo a voce.
Mappa e lavagna si cambiano SOLO con questi tag, mai scrivendo lo schema in un blocco di codice: il Giocatore non lo vedrebbe.
Solo se il Giocatore te lo chiede, `[[PDF: mappa]]` o `[[PDF: lavagna]]` ne crea un PDF (con la copia Word modificabile) nella sua cartella; aggiungi `, whatsapp` (`[[PDF: mappa, whatsapp]]`) se vuole riceverlo su WhatsApp, `, email` se per posta.
Nel parlato non leggere mai schemi o formule: rimanda alla mappa o alla lavagna ("guarda la lavagna").
"""


def topic_from_title(title: str) -> str:
    return _BROWSER_TAIL.sub("", (title or "").strip())[:120]


def looks_like_study(title: str) -> bool:
    return bool(_STUDY_RE.search(title or ""))


def slug(topic: str) -> str:
    return re.sub(r"[^\w]+", "-", topic.lower()).strip("-")[:40] or "argomento"


def map_path(vault: Path, topic: str, day: str) -> Path:
    return Path(vault) / "Studio" / f"{day}-{slug(topic)}.md"


def start_map(path: Path, topic: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(f"# {topic}\n\n", encoding="utf-8")
    return path


# placeholder notes she wrote about what she could not see ("to be completed: scroll down"): never belong in the map
_NOISE = re.compile(r"^.*(to be completed|da completare|scroll down|scorri (in )?gi[uù]|hidden by).*$", re.I | re.M)


def clean(text: str) -> str:
    return _NOISE.sub("", text)


def append_map(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(clean(text).strip("\n") + "\n\n")


BOARD_ADDENDUM = """
MAPPA E LAVAGNA: hai una mappa (Markdown) e una lavagna che puoi modificare a tuo piacimento e ogni volta che il Giocatore te lo chiede, anche fuori dallo studio; si aprono da sole. Su righe a sé, invisibili: `[[MAP: markdown]]` aggiunge alla mappa, `[[MAPSET: markdown]]` la riscrive tutta, `[[BOARD: testo]]` sostituisce la lavagna, `[[BOARD:]]` la cancella. Solo se il Giocatore te lo chiede, `[[PDF: mappa]]` o `[[PDF: lavagna]]` ne crea un PDF (con la copia Word modificabile) nella sua cartella; aggiungi `, whatsapp` se vuole riceverlo su WhatsApp, `, email` se per posta. Nel parlato non leggerne il contenuto.
"""


def set_map(path: Path, text: str) -> None:
    path.write_text(clean(text).strip(chr(10)) + chr(10), encoding="utf-8")


class Detector:
    """Needs `hits` consecutive study-like checks (a quick glance at a page is not studying); then quiet for a cooldown."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = {**DEFAULTS, **(cfg or {})}
        self.streak, self.quiet_until = 0, 0.0

    def feed(self, title: str, now: float | None = None) -> str | None:
        """-> topic to offer help on, or None."""
        now = time.time() if now is None else now
        if not self.cfg["enabled"] or now < self.quiet_until or not looks_like_study(title):
            self.streak = 0 if not looks_like_study(title) else self.streak
            return None
        self.streak += 1
        if self.streak < self.cfg["hits"]:
            return None
        self.streak, self.quiet_until = 0, now + self.cfg["cooldown_min"] * 60
        return topic_from_title(title)

    def declined(self, now: float | None = None) -> None:
        self.quiet_until = (time.time() if now is None else now) + self.cfg["declined_cooldown_min"] * 60
