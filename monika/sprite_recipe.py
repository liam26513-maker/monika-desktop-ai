"""Which Monika After Story layers make each expression, and how to stack them.

Shared by scripts/download_sprites.py (download + assemble) and the tests.
Layers are full-canvas 1280x850 PNGs. Hair: "0" is the ponytail (goes BEHIND the body), "10" is the bangs and the
side locks (go IN FRONT of the face). Stacking them the other way round hides the bangs behind the skin (bald forehead).
"""
from __future__ import annotations

# Pinned so the recipe keeps working if upstream reorganises. Bump deliberately.
REPO = "Monika-After-Story/MonikaModDev"
COMMIT = "01f1906a10e79fffd3f9e69dd68721b635bec7ab"
ASSET_DIR = "Monika After Story/game/mod_assets/monika"
RAW_URL = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"

CANVAS = (1280, 850)

# Back-to-front. Face parts are inserted between FACE_SLOT markers.
BASE_BACK = [
    "h/def/0.png",
    "b/arms-crossed-10.png", "c/def/arms-crossed-10.png",
    "b/body-def-1.png", "c/def/body-def-1.png",
    "b/body-def-0.png", "c/def/body-def-0.png",
    "b/body-def-head.png",
    "b/arms-crossed-5.png", "c/def/arms-crossed-5.png",
]
BASE_FRONT = ["h/def/10.png"]
# The ponytail layers are cut flat at this row in the source art: fade them out above it.
HAIR_FADE = {"layers": ("h/def/0.png",), "x_from": 800, "y_from": 690, "y_to": 782}

EXPRESSIONS: dict[str, dict[str, str | None]] = {
    # eyes, brows, mouth, talk (mouth while speaking), extras (list of face layer names)
    "SMILE":     dict(eyes="normal",      brows="mid",       mouth="smile",    talk="small"),
    "TEASING":   dict(eyes="winkleft",    brows="up",        mouth="smirk",    talk="smug"),
    "SERIOUS":   dict(eyes="normal",      brows="furrowed",  mouth="small",    talk="wide"),
    "CONCERNED": dict(eyes="soft",        brows="knit",      mouth="small",    talk="triangle", extras="sweatdrop-def"),
    "EXCITED":   dict(eyes="sparkle",     brows="up",        mouth="big",      talk="smile",    extras="blush-shade"),
    "THINKING":  dict(eyes="left",        brows="think",     mouth="small",    talk="triangle"),
    "SURPRISED": dict(eyes="wide",        brows="up",        mouth="gasp",     talk="small"),
    "SHY":       dict(eyes="right",       brows="knit",      mouth="small",    talk="smile",    extras="blush-full"),
    "SAD":       dict(eyes="closedsad",   brows="knit",      mouth="small",    talk="triangle", extras="tears-up"),
    "LAUGH":     dict(eyes="closedhappy", brows="up",        mouth="big",      talk="smile"),
}
ALIASES = {
    "HAPPY": "SMILE", "NEUTRAL": "SMILE", "WARM": "SMILE", "PLAYFUL": "TEASING", "SMUG": "TEASING",
    "WINK": "TEASING", "FOCUSED": "SERIOUS", "WORRIED": "CONCERNED", "SORRY": "CONCERNED",
    "HAPPY_EXCITED": "EXCITED", "THINK": "THINKING", "SURPRISE": "SURPRISED", "BLUSH": "SHY",
    "EMBARRASSED": "SHY", "LAUGHING": "LAUGH", "CRY": "SAD", "SADNESS": "SAD",
}
DEFAULT_EXPRESSION = "SMILE"


def face_layers(spec: dict, *, talking: bool) -> list[str]:
    mouth = spec["talk"] if talking else spec["mouth"]
    out = [f"f/face-eyes-{spec['eyes']}.png", f"f/face-eyebrows-{spec['brows']}.png", "f/face-nose-def.png",
           f"f/face-mouth-{mouth}.png"]
    if spec.get("extras"):
        out.append(f"f/face-{spec['extras']}.png")
    return out


def layer_stack(name: str, *, talking: bool = False) -> list[str]:
    return BASE_BACK + face_layers(EXPRESSIONS[name], talking=talking) + BASE_FRONT


def all_layer_paths() -> list[str]:
    seen: dict[str, None] = {}
    for n in EXPRESSIONS:
        for talking in (False, True):
            for p in layer_stack(n, talking=talking):
                seen[p] = None
    return list(seen)


def normalize_tag(tag: str | None) -> str:
    """Map any model-produced tag to a known expression (safe fallback: SMILE)."""
    t = (tag or "").strip().strip("[]").upper().replace(" ", "_")
    t = ALIASES.get(t, t)
    return t if t in EXPRESSIONS else DEFAULT_EXPRESSION
