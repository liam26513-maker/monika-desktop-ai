"""Build the standing-pose 'ddlc' outfit from the player's own copy of DDLC (free from ddlc.moe).

Usage: python scripts/import_ddlc.py <folder with DDLC-x.y.z-pc>   (needs: pip install unrpa)
Writes assets/sprites/ddlc/<EXPRESSION>[_talk].png (hair included, so the folder carries a `_flat` marker).
Nothing from the game is committed: assets/ is git-ignored.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
# expression -> (face letter, face letter while talking); letters are DDLC's own face layers for Monika.
FACES = {"SMILE": ("a", "b"), "CONTENT": ("j", "k"), "LAUGH": ("k", "k"), "EXCITED": ("b", "b"), "TEASING": ("e", "b"),
         "SERIOUS": ("c", "d"), "THINKING": ("f", "g"), "SHY": ("h", "i"), "CONCERNED": ("m", "n"), "SAD": ("q", "r"),
         "SURPRISED": ("o", "p")}

src = next(Path(sys.argv[1]).rglob("images.rpa"))
tmp = Path(tempfile.mkdtemp())
subprocess.run([sys.executable, "-m", "unrpa", "-mp", str(tmp), str(src)], check=True)
m = tmp / "images" / "monika"
L = lambda n: Image.open(m / f"{n}.png").convert("RGBA")
out = ROOT / "assets" / "sprites" / "ddlc"
out.mkdir(parents=True, exist_ok=True)
(out / "_flat").write_text("hair is part of these frames; do not overlay _acc hair\n")
frames = {}
for name, faces in FACES.items():
    for suffix, f in zip(("", "_talk"), faces):
        im = Image.new("RGBA", (960, 960))
        for layer in ("1l", f, "1r"):
            im.alpha_composite(L(layer))
        frames[f"{name}{suffix}"] = im
box = (min(i.getbbox()[0] for i in frames.values()), min(i.getbbox()[1] for i in frames.values()),
       max(i.getbbox()[2] for i in frames.values()), max(i.getbbox()[3] for i in frames.values()))
for k, im in frames.items():   # one common crop so the sprite does not jump between expressions
    im.crop(box).save(out / f"{k}.png")
print("OK:", len(list(out.glob('*.png'))), "frames ->", out)
