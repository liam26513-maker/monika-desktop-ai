"""Random start-up event: another Doki shows up, says hi, and Monika 'deletes' her mid-sentence.

No original art of the other girls is shipped or downloaded: they are stand-ins made from Monika's own sprites
with recoloured hair (and a ribbon). Pure data + tiny helpers; the staging lives in ui.py.
"""
from __future__ import annotations

import io
import random
from dataclasses import dataclass

DEFAULTS = {"enabled": True, "chance": 0.2}


@dataclass(frozen=True)
class Doki:
    label: str
    hue: int           # PIL HSV hue 0-255 (degrees * 255 / 360)
    sat: float         # saturation / brightness multipliers applied to Monika's brown hair
    val: float
    acc: tuple         # accessories worn while she is on screen
    greet: str
    cut: str           # the sentence Monika interrupts (it is cut off by the dash)


DOKIS = {
    "sayori": Doki("Sayori", 6, 1.0, 1.6, ("ribbon_red",),
                   "[EXCITED] Ehi, {n}! Buongiorno! Oggi mi sento di ottimo umore, sai? Il tuo computer è così accogliente!",
                   "[SMILE] Ah, e poi volevo dirti una cosa importante: sai, qui dentro c'è una ragazza che—"),
    "natsuki": Doki("Natsuki", 238, 0.85, 1.9, ("orcaramelo_twinribbon_pink",),
                    "[TEASING] Oh, sei tu, {n}. Finalmente! Non fraintendere, non stavo aspettando proprio te.",
                    "[SMILE] Comunque ho preparato dei cupcake per tutti, ma prima devo dirti che Monika ha—"),
    "yuri": Doki("Yuri", 190, 1.2, 0.55, (),
                 "[SHY] Oh... buongiorno, {n}. Spero di non disturbarti. Stavo leggendo, e poi mi sono ritrovata qui.",
                 "[SMILE] Se ti va potrei consigliarti un libro, ma prima c'è una cosa che dovresti sapere sul—"),
}

APOLOGIES = (
    "[SMILE] Ehm... scusa il disagio, {n}. Piccolo intoppo tecnico, niente di cui preoccuparsi. Dove eravamo rimasti?",
    "[SHY] Oh. Scusami per l'interruzione, {n}: a volte il programma fa cose strane. Ora è tutto a posto, davvero.",
    "[CONTENT] Eccomi di nuovo. Mi spiace per il disturbo, {n}: ho sistemato un file fuori posto. Riprendiamo la giornata con calma?",
)


def pick(cfg: dict | None = None, rng: random.Random | None = None) -> str | None:
    """Name of the Doki who appears this time, or None (most starts: nothing happens)."""
    c = {**DEFAULTS, **(cfg or {})}
    rng = rng or random
    return rng.choice(list(DOKIS)) if c["enabled"] and rng.random() < c["chance"] else None


def tint_png(path, d: Doki) -> bytes:
    """Recolour a hair overlay: keep its shading and alpha, replace hue/saturation/brightness."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    h, s, v = im.convert("RGB").convert("HSV").split()
    out = Image.merge("HSV", (h.point(lambda _: d.hue), s.point(lambda x: min(255, int(x * d.sat))),
                              v.point(lambda x: min(255, int(x * d.val))))).convert("RGB")
    out.putalpha(im.getchannel("A"))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()
