from pathlib import Path

import pytest
from PIL import Image

from monika import sprite_recipe as R
from monika.persona import BASE_PROMPT
from monika.textproc import parse_reply

from conftest import load_script

ROOT = Path(__file__).parent.parent
CACHE = ROOT / "assets" / "sprites" / "_layers"


def test_spec_expressions_exist_and_aliases_resolve():
    for tag in ("SMILE", "TEASING", "SERIOUS", "CONCERNED", "EXCITED", "THINKING"):
        assert tag in R.EXPRESSIONS
    assert all(v in R.EXPRESSIONS for v in R.ALIASES.values())
    assert R.normalize_tag("[teasing]") == "TEASING" and R.normalize_tag("???") == "SMILE" and R.normalize_tag(None) == "SMILE"


def test_every_tag_advertised_in_the_prompt_is_a_real_expression():
    import re
    for t in re.findall(r"\[([A-Z]+)\]", BASE_PROMPT.split("FORMATO")[1]):
        if t != "REMEMBER":
            assert t in R.EXPRESSIONS, t
            assert parse_reply(f"[{t}] x").tag == t


def test_layer_stack_order_and_talk_variant():
    s = R.layer_stack("SMILE")
    # Regression (seen on screen: bald forehead): ponytail behind everything, bangs above the face, last.
    assert s[0] == "h/def/0.png" and s[-1] == "h/def/10.png"
    assert s.index("f/face-eyes-normal.png") < s.index("h/def/10.png")
    assert s.index("b/body-def-0.png") < s.index("f/face-mouth-smile.png")
    assert "f/face-mouth-small.png" in R.layer_stack("SMILE", talking=True)
    assert len(set(R.all_layer_paths())) == len(R.all_layer_paths())


@pytest.mark.skipif(not CACHE.exists(), reason="sprites not downloaded")
def test_all_layers_cached_and_assembly_matches_recipe(tmp_path, monkeypatch):
    dl = load_script("download_sprites")
    for p in R.all_layer_paths():
        assert (CACHE / p).exists(), p
        assert Image.open(CACHE / p).size == R.CANVAS
    monkeypatch.setattr(dl, "OUT", tmp_path)
    meta = dl.assemble()
    for n in R.EXPRESSIONS:
        assert (tmp_path / f"{n}.png").exists() and (tmp_path / f"{n}_talk.png").exists()
    assert Image.open(tmp_path / "SMILE.png").size == tuple(meta["size"])
    # talking frame must actually differ from the closed-mouth one
    a, b = Image.open(tmp_path / "SMILE.png"), Image.open(tmp_path / "SMILE_talk.png")
    assert a.tobytes() != b.tobytes()


def test_download_urls_are_pinned_and_encoded():
    dl = load_script("download_sprites")
    u = dl.layer_url("b/body-def-0.png")
    assert R.COMMIT in u and "Monika%20After%20Story" in u and u.endswith("b/body-def-0.png")


def test_outfit_and_hair_only_swap_their_own_layers():
    base, alt = R.layer_stack("SMILE"), R.layer_stack("SMILE", outfit="blackdress", hair="braided")
    assert len(base) == len(alt)
    assert alt[0] == "h/braided/0.png" and alt[-1] == "h/braided/10.png"
    assert "c/blackdress/body-def-1.png" in alt and not any(x.startswith("c/def/") for x in alt)
    assert all(R.all_layer_paths(o, h) for o in R.OUTFITS for h in R.HAIRS)


def test_costume_packs_resolve_to_their_own_folders_and_skip_missing_sleeves():
    assert R.asset_dir("c/hatana_2b/body-def-0.png").startswith("spritepacks/released/hatana/")
    assert R.asset_dir("c/def/body-def-0.png") == R.ASSET_DIR and R.asset_dir("b/body-def-0.png") == R.ASSET_DIR
    assert "c/marisa/arms-crossed-10.png" not in R.base_back("marisa") and "c/rin/arms-crossed-10.png" in R.base_back("rin")
    assert set(R.OUTFIT_SOURCES) <= set(R.OUTFITS) and set(R.NO_ARMS_FRONT) <= set(R.OUTFITS)
    assert all(o in R.OUTFIT_LABELS for o in R.OUTFITS) and R.normalize_outfit("Miku") == "orcaramelo_hatsune_miku"
