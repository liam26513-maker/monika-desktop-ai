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


# Accessories are drawn at run time on top of the finished sprite (so they work with every outfit): the back-slot layer
# goes behind the sprite, the front-slot layer in front of it. Same repo/dir rules as the outfits.
ACCESSORIES: dict[str, tuple[str, str, str]] = {   # name -> (repo dir, back-slot layer, front-slot layer)
    "ribbon_def": (ASSET_DIR, "a/ribbon_def/0.png", "a/ribbon_def/5.png"),
    "ribbon_black": (ASSET_DIR, "a/ribbon_black/0.png", "a/ribbon_black/5.png"),
    "ribbon_red": (ASSET_DIR, "a/ribbon_red/0.png", "a/ribbon_red/5.png"),
    "ribbon_blue": (ASSET_DIR, "a/ribbon_blue/0.png", "a/ribbon_blue/5.png"),
    "ribbon_pink": (ASSET_DIR, "a/ribbon_pink/0.png", "a/ribbon_pink/5.png"),
    "ribbon_teal": (ASSET_DIR, "a/ribbon_teal/0.png", "a/ribbon_teal/5.png"),
    "flower_crown": (ASSET_DIR, "a/flower_crown/0.png", "a/flower_crown/5.png"),
    "ear_rose": (ASSET_DIR, "a/ear_rose/0.png", "a/ear_rose/5.png"),
    "earrings_diamond_pink": (ASSET_DIR, "a/earrings_diamond_pink/0.png", "a/earrings_diamond_pink/5.png"),
    "grayhearts_hairclip": (ASSET_DIR, "a/grayhearts_hairclip/0.png", "a/grayhearts_hairclip/5.png"),
    "pinkdiamonds_hairclip": (ASSET_DIR, "a/pinkdiamonds_hairclip/0.png", "a/pinkdiamonds_hairclip/5.png"),
    "holly_hairclip": (ASSET_DIR, "a/holly_hairclip/0.png", "a/holly_hairclip/5.png"),
    "rin_ears": (ASSET_DIR, "a/rin_ears/0.png", "a/rin_ears/5.png"),
    "diamond_necklace_pink": (ASSET_DIR, "a/diamond_necklace_pink/0-0.png", "a/diamond_necklace_pink/5-0.png"),
    "musicnote_necklace_gold": (ASSET_DIR, "a/musicnote_necklace_gold/0-0.png", "a/musicnote_necklace_gold/5-0.png"),
    "orcaramelo_hatsune_miku_headset": (ASSET_DIR, "a/orcaramelo_hatsune_miku_headset/0.png", "a/orcaramelo_hatsune_miku_headset/5.png"),
    "orcaramelo_hatsune_miku_twinsquares": (ASSET_DIR, "a/orcaramelo_hatsune_miku_twinsquares/0.png", "a/orcaramelo_hatsune_miku_twinsquares/5.png"),
    "hatana_uma_ears": (f"{_PACKS}/hatana/hatana-tracen-uniform/mod_assets/monika", "a/hatana_uma_ears/0.png", "a/hatana_uma_ears/5.png"),
    "hatana_tracen_uniform_head_bow_white": (f"{_PACKS}/hatana/hatana-tracen-uniform/mod_assets/monika", "a/hatana_tracen_uniform_head_bow_white/0.png", "a/hatana_tracen_uniform_head_bow_white/5.png"),
    "briaryoung_earrings_pearls": (f"{_PACKS}/briaryoung/briaryoung-acs-earrings-pearls/mod_assets/monika", "a/acs-briaryoung_earrings_pearls-0.png", "a/acs-briaryoung_earrings_pearls-5.png"),
    "briaryoung_choker_daisy_white": (f"{_PACKS}/briaryoung/briaryoung-chokers-pack-01/mod_assets/monika", "a/acs-briaryoung_choker_daisy_white-0-0.png", "a/acs-briaryoung_choker_daisy_white-5-0.png"),
    "orcaramelo_sakuya_izayoi_headband": (f"{_PACKS}/orca/Orcaramelo-sakuya/mod_assets/monika", "a/acs-orcaramelo_sakuya_izayoi_headband-0.png", "a/acs-orcaramelo_sakuya_izayoi_headband-5.png"),
    "jmo_hairclip_cherry": (f"{_PACKS}/jmo/JMO-hairclips/mod_assets/monika", "a/acs-jmo_hairclip_cherry-0.png", "a/acs-jmo_hairclip_cherry-5.png"),
    "jmo_hairclip_heart": (f"{_PACKS}/jmo/JMO-hairclips/mod_assets/monika", "a/acs-jmo_hairclip_heart-0.png", "a/acs-jmo_hairclip_heart-5.png"),
    "velius94_bunnyscrunchie_blue": (f"{_PACKS}/velius94/Velius94-WhiteNavyBlueDress/mod_assets/monika", "a/acs-velius94_bunnyscrunchie_blue-0.png", "a/acs-velius94_bunnyscrunchie_blue-5.png"),
    "orcaramelo_twinribbon_pink": (f"{_PACKS}/orca/Orcaramelo-twinribbons/mod_assets/monika", "a/acs-orcaramelo_twinribbon_pink-0.png", "a/acs-orcaramelo_twinribbon_pink-5.png"),
    "orcaramelo_hairflower_pink": (f"{_PACKS}/orca/Orcaramelo-shellbikini/mod_assets/monika", "a/acs-orcaramelo_hairflower_pink-0.png", "a/acs-orcaramelo_hairflower_pink-5.png"),
}


_ACC_REL_DIR = {rel: d for d, back, front in ACCESSORIES.values() for rel in (back, front)}


def asset_dir(rel: str) -> str:
    """Repo directory a layer path (c/<outfit>/x.png, a/<accessory file> ...) is downloaded from."""
    if rel in _ACC_REL_DIR:
        return _ACC_REL_DIR[rel]
    parts = rel.split("/")
    return OUTFIT_SOURCES.get(parts[1], ASSET_DIR) if parts[0] == "c" and len(parts) > 2 else ASSET_DIR


# Where the accessory's front-slot piece goes. "behind": right after the back hair, under the body (long ribbons, ears:
# they peek out around the head). "top" (default): over everything, even the bangs (crowns, clips, necklaces).
# The back-slot piece always goes behind the whole sprite.
BEHIND = ("ribbon_def", "ribbon_black", "ribbon_red", "ribbon_blue", "ribbon_pink", "ribbon_teal", "orcaramelo_twinribbon_pink",
          "rin_ears", "orcaramelo_hatsune_miku_headset")
ACC_LABELS = {"ribbon_def": "il suo nastro bianco e celeste", "ribbon_black": "nastro nero", "ribbon_red": "nastro rosso",
              "ribbon_blue": "nastro azzurro", "ribbon_pink": "nastro rosa", "ribbon_teal": "nastro turchese",
              "flower_crown": "corona di fiori", "ear_rose": "rosa dietro l'orecchio", "earrings_diamond_pink": "orecchini rosa",
              "grayhearts_hairclip": "fermaglio con cuori grigi", "pinkdiamonds_hairclip": "fermaglio rosa",
              "holly_hairclip": "fermaglio di agrifoglio (Natale)", "rin_ears": "orecchie da gatta",
              "diamond_necklace_pink": "collana con diamante rosa", "musicnote_necklace_gold": "collana con nota musicale",
              "orcaramelo_hatsune_miku_headset": "cuffia con microfono (Miku)", "orcaramelo_hatsune_miku_twinsquares": "decorazioni di Miku",
              "hatana_uma_ears": "orecchie da cavallina (Umamusume)", "hatana_tracen_uniform_head_bow_white": "fiocco bianco",
              "briaryoung_earrings_pearls": "orecchini di perle", "briaryoung_choker_daisy_white": "girocollo con margherite",
              "orcaramelo_sakuya_izayoi_headband": "cuffietta da cameriera", "jmo_hairclip_cherry": "fermaglio a ciliegia",
              "jmo_hairclip_heart": "fermaglio a cuore", "velius94_bunnyscrunchie_blue": "elastico blu a coniglietto",
              "orcaramelo_twinribbon_pink": "due nastri rosa", "orcaramelo_hairflower_pink": "fiore rosa tra i capelli"}


def normalize_accessories(value) -> list[str] | None:
    """Model-produced accessory list ('ribbon_red, flower_crown' / 'none') -> known names. None = not mentioned/invalid;
    [] = take everything off."""
    if value is None:
        return None
    text = value if isinstance(value, str) else ",".join(map(str, value))
    items = [t.strip().lower().replace(" ", "_") for t in text.replace(";", ",").split(",") if t.strip()]
    if not items or any(i in ("none", "nessuno", "niente", "nulla") for i in items):
        return []
    known = [i for i in items if i in ACCESSORIES]
    return list(dict.fromkeys(known)) or None


def accessory_layers() -> list[str]:
    return [rel for _d, back, front in ACCESSORIES.values() for rel in (back, front)]


HAIRS = ("def", "down", "downtiedstrand", "braided")
DEFAULT_OUTFIT, DEFAULT_HAIR = "def", "def"
OUTFIT_ALIASES = {"divisa": "def", "uniforme": "def", "uniform": "def", "default": "def", "scuola": "def", "vestito nero": "blackdress",
                  "abito nero": "blackdress", "nero": "blackdress", "black": "blackdress", "rosa": "blackpinkdress",
                  "maglietta": "nou_shirt", "t-shirt": "nou_shirt", "tshirt": "nou_shirt", "casual": "nou_shirt",
                  "2b": "hatana_2b", "miku": "orcaramelo_hatsune_miku", "hatsune_miku": "orcaramelo_hatsune_miku",
                  "sakuya": "orcaramelo_sakuya_izayoi", "tracen": "hatana_tracen_uniform", "jurassic_park": "briaryoung_tshirt_jurassic_park",
                  "jurassic_world": "briaryoung_tshirt_jurassic_world", "orin": "rin", "natale": "santa", "natalizio": "santa", "rosso": "santa", "christmas": "santa"}
# Built locally from the player's own DDLC copy by scripts/import_ddlc.py (standing pose, original art, never committed).
LOCAL_OUTFITS = {"ddlc": "posa in piedi originale del gioco, braccia lungo i fianchi",
                 "ddlc_punta": "posa in piedi originale del gioco, mano sul fianco e dito alzato (da spiegazione)",
                 "ddlc_inchino": "posa originale del gioco inchinata in avanti, giocosa (solo sorriso e bocca aperta)"}
OUTFIT_LABELS = {**LOCAL_OUTFITS, "rin": "costume ispirato a Orin (Touhou)", "marisa": "costume ispirato a Marisa (Touhou)",
                 "hatana_2b": "costume ispirato a 2B (NieR:Automata)", "orcaramelo_hatsune_miku": "costume ispirato a Hatsune Miku",
                 "orcaramelo_sakuya_izayoi": "costume ispirato a Sakuya (Touhou)",
                 "hatana_tracen_uniform": "divisa dell'accademia Tracen (Umamusume)",
                 "briaryoung_tshirt_jurassic_park": "maglietta di Jurassic Park", "briaryoung_tshirt_jurassic_world": "maglietta di Jurassic World",
                 "def": "la divisa del club", "blackdress": "vestito nero elegante", "blackpinkdress": "vestito nero con dettagli rosa",
                 "nou_shirt": "maglietta colorata, casual", "santa": "maglione rosso natalizio"}


OUTFIT_ALIASES.update({o: o for o in LOCAL_OUTFITS})


def normalize_outfit(name: str | None) -> str | None:
    """Model-produced outfit name -> known outfit, or None (never invent a folder that does not exist)."""
    n = (name or "").strip().strip("[]").lower().replace(" ", "_") if (name or "").strip().lower() not in OUTFIT_ALIASES else (name or "").strip().lower()
    n = OUTFIT_ALIASES.get(n, n)
    return n if n in OUTFITS or n in LOCAL_OUTFITS else None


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
    "CONTENT":   dict(eyes="closedhappy", brows="mid",       mouth="smile",    talk="small",    extras="blush-shade"),
}
ALIASES = {
    "HAPPY": "SMILE", "NEUTRAL": "SMILE", "WARM": "SMILE", "PLAYFUL": "TEASING", "SMUG": "TEASING",
    "WINK": "TEASING", "FOCUSED": "SERIOUS", "WORRIED": "CONCERNED", "SORRY": "CONCERNED",
    "HAPPY_EXCITED": "EXCITED", "THINK": "THINKING", "SURPRISE": "SURPRISED", "BLUSH": "SHY",
    "EMBARRASSED": "SHY", "PURR": "CONTENT", "RELAXED": "CONTENT", "CALM": "CONTENT", "COMFORTABLE": "CONTENT", "LAUGHING": "LAUGH", "CRY": "SAD", "SADNESS": "SAD",
}
DEFAULT_EXPRESSION = "SMILE"


def face_layers(spec: dict, *, talking: bool) -> list[str]:
    mouth = spec["talk"] if talking else spec["mouth"]
    out = [f"f/face-eyes-{spec['eyes']}.png", f"f/face-eyebrows-{spec['brows']}.png", "f/face-nose-def.png",
           f"f/face-mouth-{mouth}.png"]
    if spec.get("extras"):
        out.append(f"f/face-{spec['extras']}.png")
    return out


def layer_stack(name: str, *, talking: bool = False, outfit: str = DEFAULT_OUTFIT, hair: str = DEFAULT_HAIR,
                with_hair: bool = True) -> list[str]:
    """Back-to-front. The saved sprites leave both hair layers out (with_hair=False): the UI draws them as separate
    overlays so accessories can sit between hair and body (ribbons) or over everything (crowns)."""
    stack = base_back(outfit, hair) + face_layers(EXPRESSIONS[name], talking=talking) + base_front(hair)
    return stack if with_hair else stack[1:-1]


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
