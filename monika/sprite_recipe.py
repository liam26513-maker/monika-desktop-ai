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

# Wardrobe from the main game folder with every layer the seated pose needs (no cosplay/trademarked costumes).
OUTFITS = ("def", "blackdress", "blackpinkdress", "nou_shirt", "santa",
           # costumes of other franchises (fan art from community sprite packs: personal use only, never redistribute)
           "rin", "marisa", "hatana_2b", "orcaramelo_hatsune_miku", "orcaramelo_sakuya_izayoi", "hatana_tracen_uniform",
           "briaryoung_tshirt_jurassic_park", "briaryoung_tshirt_jurassic_world")
_PACKS = "spritepacks/released"
# Outfits that live outside the main game folder: outfit -> directory (in the repo) that holds its c/<outfit>/ layers.
OUTFIT_SOURCES = {"hatana_2b": f"{_PACKS}/hatana/hatana-2B/mod_assets/monika",
                  "orcaramelo_hatsune_miku": f"{_PACKS}/orca/Orcaramelo-miku/mod_assets/monika",
                  "orcaramelo_sakuya_izayoi": f"{_PACKS}/orca/Orcaramelo-sakuya/mod_assets/monika",
                  "hatana_tracen_uniform": f"{_PACKS}/hatana/hatana-tracen-uniform/mod_assets/monika",
                  "briaryoung_tshirt_jurassic_park": f"{_PACKS}/briaryoung/briaryoung-tshirt-jurassic-park/mod_assets/monika",
                  "briaryoung_tshirt_jurassic_world": f"{_PACKS}/briaryoung/briaryoung-tshirt-jurassic-world/mod_assets/monika"}
# Sleeveless/short-sleeve outfits ship no front-arms layer for the crossed-arms pose.
NO_ARMS_FRONT = {"marisa", "orcaramelo_sakuya_izayoi", "briaryoung_tshirt_jurassic_park", "briaryoung_tshirt_jurassic_world"}


def asset_dir(rel: str) -> str:
    """Repo directory a layer path (c/<outfit>/x.png ...) is downloaded from."""
    parts = rel.split("/")
    return OUTFIT_SOURCES.get(parts[1], ASSET_DIR) if parts[0] == "c" and len(parts) > 2 else ASSET_DIR


HAIRS = ("def", "down", "downtiedstrand", "braided")
DEFAULT_OUTFIT, DEFAULT_HAIR = "def", "def"
OUTFIT_ALIASES = {"divisa": "def", "uniforme": "def", "uniform": "def", "default": "def", "scuola": "def", "vestito nero": "blackdress",
                  "abito nero": "blackdress", "nero": "blackdress", "black": "blackdress", "rosa": "blackpinkdress",
                  "maglietta": "nou_shirt", "t-shirt": "nou_shirt", "tshirt": "nou_shirt", "casual": "nou_shirt",
                  "2b": "hatana_2b", "miku": "orcaramelo_hatsune_miku", "hatsune_miku": "orcaramelo_hatsune_miku",
                  "sakuya": "orcaramelo_sakuya_izayoi", "tracen": "hatana_tracen_uniform", "jurassic_park": "briaryoung_tshirt_jurassic_park",
                  "jurassic_world": "briaryoung_tshirt_jurassic_world", "orin": "rin", "natale": "santa", "natalizio": "santa", "rosso": "santa", "christmas": "santa"}
OUTFIT_LABELS = {"rin": "costume ispirato a Orin (Touhou)", "marisa": "costume ispirato a Marisa (Touhou)",
                 "hatana_2b": "costume ispirato a 2B (NieR:Automata)", "orcaramelo_hatsune_miku": "costume ispirato a Hatsune Miku",
                 "orcaramelo_sakuya_izayoi": "costume ispirato a Sakuya (Touhou)",
                 "hatana_tracen_uniform": "divisa dell'accademia Tracen (Umamusume)",
                 "briaryoung_tshirt_jurassic_park": "maglietta di Jurassic Park", "briaryoung_tshirt_jurassic_world": "maglietta di Jurassic World",
                 "def": "la divisa del club", "blackdress": "vestito nero elegante", "blackpinkdress": "vestito nero con dettagli rosa",
                 "nou_shirt": "maglietta colorata, casual", "santa": "maglione rosso natalizio"}


def normalize_outfit(name: str | None) -> str | None:
    """Model-produced outfit name -> known outfit, or None (never invent a folder that does not exist)."""
    n = (name or "").strip().strip("[]").lower().replace(" ", "_") if (name or "").strip().lower() not in OUTFIT_ALIASES else (name or "").strip().lower()
    n = OUTFIT_ALIASES.get(n, n)
    return n if n in OUTFITS else None


def base_back(outfit: str = DEFAULT_OUTFIT, hair: str = DEFAULT_HAIR) -> list[str]:
    """Back-to-front layers behind the face. The body is the same for every outfit; only the clothes layers change."""
    c = f"c/{outfit}"
    return [f"h/{hair}/0.png",
            "b/arms-crossed-10.png", *([] if outfit in NO_ARMS_FRONT else [f"{c}/arms-crossed-10.png"]),
            "b/body-def-1.png", f"{c}/body-def-1.png",
            "b/body-def-0.png", f"{c}/body-def-0.png",
            "b/body-def-head.png",
            "b/arms-crossed-5.png", f"{c}/arms-crossed-5.png"]


def base_front(hair: str = DEFAULT_HAIR) -> list[str]:
    return [f"h/{hair}/10.png"]


BASE_BACK, BASE_FRONT = base_back(), base_front()   # default look (kept for the tests)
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


def layer_stack(name: str, *, talking: bool = False, outfit: str = DEFAULT_OUTFIT, hair: str = DEFAULT_HAIR) -> list[str]:
    return base_back(outfit, hair) + face_layers(EXPRESSIONS[name], talking=talking) + base_front(hair)


def all_layer_paths(outfit: str = DEFAULT_OUTFIT, hair: str = DEFAULT_HAIR) -> list[str]:
    seen: dict[str, None] = {}
    for n in EXPRESSIONS:
        for talking in (False, True):
            for p in layer_stack(n, talking=talking, outfit=outfit, hair=hair):
                seen[p] = None
    return list(seen)


def normalize_tag(tag: str | None) -> str:
    """Map any model-produced tag to a known expression (safe fallback: SMILE)."""
    t = (tag or "").strip().strip("[]").upper().replace(" ", "_")
    t = ALIASES.get(t, t)
    return t if t in EXPRESSIONS else DEFAULT_EXPRESSION
