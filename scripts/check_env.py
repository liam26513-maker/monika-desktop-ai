#!/usr/bin/env python
"""Environment check for Monika Desktop AI (hardware, packages, keys, sprites, voice sample)."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from monika.config import load_config, load_env  # noqa: E402
from monika.hardware import report  # noqa: E402
from monika.tts import ref_problem  # noqa: E402

load_env()
cfg = load_config()
print(report())
print("\nChiavi API:")
print("  Gemini  :", "OK" if os.environ.get("GEMINI_API_KEY") else "MANCA  (https://aistudio.google.com/apikey)")
print("  Claude  :", "OK" if os.environ.get("ANTHROPIC_API_KEY") else "MANCA  (https://console.anthropic.com/settings/keys)")
n = len([f for f in (ROOT / "assets" / "sprites").glob("*.png") if not f.name.startswith("_")]) if (ROOT / "assets" / "sprites").exists() else 0
print(f"\nSprite  : {'OK' if n >= 10 else 'MANCANO'} ({n} PNG)  -> python scripts/download_sprites.py")
p = ref_problem(ROOT / cfg["tts"]["ref_wav"])
print("Campione voce:", "OK" if p is None else f"in attesa - {p}  (vedi assets/voice/README.md)")
