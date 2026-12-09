"""Build the standing sprites from the player's own copy of DDLC (free from ddlc.moe).

Usage: python scripts/import_ddlc.py <folder with DDLC-x.y.z-pc>   (needs: pip install unrpa)
Writes, under assets/sprites/: ddlc, ddlc_punta, ddlc_inchino (Monika's poses) and doki_<name> (Natsuki, Sayori, Yuri),
each as <EXPRESSION>[_talk].png with the hair included, so every folder carries a `_flat` marker.
Nothing from the game is committed: assets/ is git-ignored.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
# expression -> (face letter, face letter while talking); letters are DDLC's own face layers.
MONIKA_FACES = {"SMILE": ("a", "b"), "CONTENT": ("j", "k"), "LAUGH": ("k", "k"), "EXCITED": ("b", "b"), "TEASING": ("e", "b"),
                "SERIOUS": ("c", "d"), "THINKING": ("f", "g"), "SHY": ("h", "i"), "CONCERNED": ("m", "n"), "SAD": ("q", "r"),
                "SURPRISED": ("o", "p")}
# The other girls: fewer expressions, anything else falls back to SMILE.
DOKI_FACES = {"SMILE": ("a", "b"), "EXCITED": ("d", "d"), "TEASING": ("j", "b"), "SHY": ("i", "h"), "SURPRISED": ("c", "c")}
# output folder -> (character, body layers [left, right], faces). Pose 3 of Monika is one finished image: no face layers.
SETS = {"ddlc": ("monika", ("1l", "1r"), MONIKA_FACES), "ddlc_punta": ("monika", ("2l", "2r"), MONIKA_FACES),
        **{f"doki_{w}": (w, ("1l", "1r"), DOKI_FACES) for w in ("natsuki", "sayori", "yuri")}}
LEAN = {e: ("3a", "3b") for e in ("SMILE", "CONTENT", "TEASING", "EXCITED", "SHY")}   # closed / open mouth


def main() -> None:
    src = next(Path(sys.argv[1]).rglob("images.rpa"))
    tmp = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, "-m", "unrpa", "-mp", str(tmp), str(src)], check=True)

    def layer(who: str, n: str) -> Image.Image:
        return Image.open(tmp / "images" / who / f"{n}.png").convert("RGBA")

    sets: dict[str, dict[str, Image.Image]] = {}
    for out, (who, (left, right), faces) in SETS.items():
        frames = {}
        for name, pair in faces.items():
            for suffix, f in zip(("", "_talk"), pair):
                im = Image.new("RGBA", (960, 960))
                for n in (left, f, right):
                    im.alpha_composite(layer(who, n))
                frames[f"{name}{suffix}"] = im
        sets[out] = frames
    sets["ddlc_inchino"] = {f"{e}{s}": layer("monika", n) for e, pair in LEAN.items() for s, n in zip(("", "_talk"), pair)}

    # One common crop for everything: the girls keep their relative height and the sprite never jumps between frames.
    boxes = [im.getbbox() for fr in sets.values() for im in fr.values()]
    box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    for out, frames in sets.items():
        d = ROOT / "assets" / "sprites" / out
        d.mkdir(parents=True, exist_ok=True)
        (d / "_flat").write_text("hair is part of these frames; do not overlay _acc hair")
        for k, im in frames.items():
            im.crop(box).save(d / f"{k}.png")
        print("OK:", out, len(frames), "frames")

    # Phone: Monika's chibi stickers from the poem game, doubled in size. _1 = calm, _2 = waving, mouth open.
    calm, wave = ("SMILE", "CONTENT", "SHY", "THINKING", "SERIOUS", "CONCERNED", "SAD"), ("EXCITED", "LAUGH", "TEASING", "SURPRISED")
    s1, s2 = (Image.open(tmp / "gui" / "poemgame" / f"m_sticker_{n}.png").convert("RGBA") for n in (1, 2))
    d = ROOT / "assets" / "sprites_phone"
    d.mkdir(parents=True, exist_ok=True)
    big = lambda im: im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    for names, (a, b) in ((calm, (s1, s2)), (wave, (s2, s1))):
        for n in names:
            big(a).save(d / f"{n}.png")
            big(b).save(d / f"{n}_talk.png")
    print("OK: sprites_phone", len(list(d.glob("*.png"))), "frames")


if __name__ == "__main__":
    main()
