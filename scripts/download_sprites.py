#!/usr/bin/env python
"""Download Monika's sprite layers from GitHub and assemble one PNG per expression.

    python scripts/download_sprites.py            # download (cached) + assemble
    python scripts/download_sprites.py --offline  # re-assemble from cached layers only
    python scripts/download_sprites.py --sheet    # also write a contact sheet to inspect results

Assets come from the Monika After Story mod repo (a DDLC fan project). They are fetched onto
YOUR machine for personal use and are never part of this project's files. Do not redistribute them.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from monika import sprite_recipe as R  # noqa: E402

OUT = ROOT / "assets" / "sprites"
CACHE = OUT / "_layers"


def layer_url(rel: str) -> str:
    path = urllib.parse.quote(f"{R.ASSET_DIR}/{rel}")
    return R.RAW_URL.format(repo=R.REPO, commit=R.COMMIT, path=path)


def fetch(rel: str, retries: int = 4) -> tuple[str, str | None]:
    dest = CACHE / rel
    if dest.exists() and dest.stat().st_size > 0:
        return rel, None
    last = ""
    for i in range(retries):
        try:
            req = urllib.request.Request(layer_url(rel), headers={"User-Agent": "MonikaDesktopAI-sprite-fetch"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            Image.open(io.BytesIO(data)).verify()  # reject HTML error pages / truncated files
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return rel, None
        except Exception as e:  # noqa: BLE001 - report and retry any network/format error
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (i + 1))
    return rel, last


def download(paths: list[str]) -> list[str]:
    CACHE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(fetch, paths))
    failed = [f"{rel}: {err}" for rel, err in results if err]
    return failed


def _load(rel: str) -> Image.Image:
    return Image.open(CACHE / rel).convert("RGBA")


def _faded(rel: str) -> Image.Image:
    """Source ponytail art is cut flat; fade that cut so it doesn't look chopped."""
    im = _load(rel)
    h = R.HAIR_FADE
    if rel not in h["layers"]:
        return im
    a = im.getchannel("A")
    px = a.load()
    span = max(1, h["y_to"] - h["y_from"])
    for y in range(h["y_from"], min(im.height, h["y_to"] + 1)):
        k = 1.0 - (y - h["y_from"]) / span
        for x in range(h["x_from"], im.width):
            if px[x, y]:
                px[x, y] = int(px[x, y] * k)
    im.putalpha(a)
    # rows below the cut are empty in the source but clear them explicitly
    return im


def compose(stack: list[str]) -> Image.Image:
    canvas = Image.new("RGBA", R.CANVAS, (0, 0, 0, 0))
    for rel in stack:
        canvas = Image.alpha_composite(canvas, _faded(rel))
    return canvas


def assemble(outfit: str = R.DEFAULT_OUTFIT, hair: str = R.DEFAULT_HAIR) -> dict:
    frames: dict[str, Image.Image] = {}
    for name in R.EXPRESSIONS:
        for talking in (False, True):
            frames[f"{name}{'_talk' if talking else ''}"] = compose(R.layer_stack(name, talking=talking, outfit=outfit, hair=hair))
    # one shared crop so the head never jumps between expressions
    box = None
    for im in frames.values():
        b = im.getchannel("A").getbbox()
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    OUT.mkdir(parents=True, exist_ok=True)
    for key, im in frames.items():
        im.crop(box).save(OUT / f"{key}.png", optimize=True)
    meta = {"crop": box, "size": [box[2] - box[0], box[3] - box[1]], "expressions": list(R.EXPRESSIONS),
            "outfit": outfit, "hair": hair,
            "source": f"https://github.com/{R.REPO}/tree/{R.COMMIT}"}
    (OUT / "manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def contact_sheet() -> Path:
    names = list(R.EXPRESSIONS)
    ims = [Image.open(OUT / f"{n}.png") for n in names]
    w, h = ims[0].size
    s = 0.34
    tw, th = int(w * s), int(h * s)
    cols = 5
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * tw, rows * th), (45, 45, 55, 255))
    for i, im in enumerate(ims):
        sheet.alpha_composite(im.resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    p = OUT / "_contact_sheet.png"
    sheet.convert("RGB").save(p)
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="skip downloading, use cached layers")
    ap.add_argument("--sheet", action="store_true", help="write assets/sprites/_contact_sheet.png")
    ap.add_argument("--outfit", default=None, choices=R.OUTFITS, help="clothes (default: ui.outfit in config, else 'def')")
    ap.add_argument("--hair", default=None, choices=R.HAIRS, help="hair style (default: ui.hair in config, else 'def')")
    ap.add_argument("--list", action="store_true", help="print the available outfits and hair styles")
    a = ap.parse_args(argv)
    if a.list:
        print("outfit:", ", ".join(R.OUTFITS))
        print("hair:  ", ", ".join(R.HAIRS))
        return 0
    from monika.config import load_config
    ui = load_config().get("ui", {})
    outfit, hair = a.outfit or ui.get("outfit", R.DEFAULT_OUTFIT), a.hair or ui.get("hair", R.DEFAULT_HAIR)
    if outfit not in R.OUTFITS or hair not in R.HAIRS:
        print(f"Unknown outfit/hair: {outfit}/{hair}. Use --list.", file=sys.stderr)
        return 1
    paths = R.all_layer_paths(outfit, hair)
    if not a.offline:
        print(f"Downloading {len(paths)} layers from {R.REPO}@{R.COMMIT[:7]} ...")
        failed = download(paths)
        if failed:
            print("FAILED:\n  " + "\n  ".join(failed), file=sys.stderr)
            print("The app still runs (placeholder sprite). Fix your network and re-run this script.", file=sys.stderr)
            return 1
    missing = [p for p in paths if not (CACHE / p).exists()]
    if missing:
        print(f"Missing cached layers (run without --offline): {missing[:3]}...", file=sys.stderr)
        return 1
    meta = assemble(outfit, hair)
    print(f"OK [{outfit}/{hair}]: {len(R.EXPRESSIONS)} expressions (+talk frames) -> {OUT}  size={meta['size']}")
    if a.sheet:
        print("Contact sheet:", contact_sheet())
    return 0


if __name__ == "__main__":
    sys.exit(main())
