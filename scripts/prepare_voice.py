#!/usr/bin/env python
"""Turn any recording into a clean reference sample for voice cloning: assets/voice/monika_ref.wav

    python scripts/prepare_voice.py my_recording.mp3
    python scripts/prepare_voice.py my_recording.wav --start 12.5 --end 21     # pick the best part yourself

Output: mono, 24 kHz, 16-bit WAV, 6-10 s of speech, silence trimmed, peak at -3 dBFS.
Needs: numpy, scipy, soundfile (pip install -r requirements-voice.txt).
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SR_OUT = 24000
MIN_S, MAX_S = 6.0, 10.0
FRAME = 0.02


@dataclass
class Report:
    seconds: float = 0.0
    speech_ratio: float = 0.0
    clipped_pct: float = 0.0
    snr_db: float = 0.0
    warnings: list[str] = field(default_factory=list)


def load_mono(path: Path) -> tuple[np.ndarray, int]:
    import soundfile as sf
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return x.mean(axis=1), sr


def _frame_db(x: np.ndarray, sr: int) -> np.ndarray:
    n = max(1, int(sr * FRAME))
    k = len(x) // n
    if k == 0:
        return np.array([-120.0])
    rms = np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def _active(db: np.ndarray) -> np.ndarray:
    """Frames that are speech: within 30 dB of the loud frames (and above a floor)."""
    return db > max(np.percentile(db, 95) - 30, -60)


def process(x: np.ndarray, sr: int, start: float | None = None, end: float | None = None) -> tuple[np.ndarray, Report]:
    from scipy.signal import resample_poly
    rep = Report()
    clipped = float((np.abs(x) >= 0.999).mean() * 100) if len(x) else 0.0
    if start is not None or end is not None:
        x = x[int((start or 0) * sr): int(end * sr) if end else None]
    if sr != SR_OUT:
        from math import gcd
        g = gcd(sr, SR_OUT)
        x = resample_poly(x, SR_OUT // g, sr // g).astype(np.float32)
    n = int(SR_OUT * FRAME)
    db = _frame_db(x, SR_OUT)
    act = _active(db)
    if act.any():                                   # trim leading/trailing silence, keep 0.15 s of air
        first, last = np.argmax(act), len(act) - 1 - np.argmax(act[::-1])
        pad = int(0.15 / FRAME)
        x = x[max(0, first - pad) * n: (last + 1 + pad) * n]
        db, act = _frame_db(x, SR_OUT), _active(_frame_db(x, SR_OUT))
    win = int(MAX_S / FRAME)
    if len(act) > win:                              # too long: keep the 10 s window with the most speech
        sums = np.convolve(act.astype(int), np.ones(win, dtype=int), "valid")
        s = int(np.argmax(sums))
        x = x[s * n: (s + win) * n]
        db, act = _frame_db(x, SR_OUT), _active(_frame_db(x, SR_OUT))
    peak = float(np.abs(x).max()) or 1.0
    y = (x / peak * 10 ** (-3 / 20)).astype(np.float32)
    rep.seconds = len(y) / SR_OUT
    rep.speech_ratio = float(act.mean()) if len(act) else 0.0
    rep.clipped_pct = clipped
    rep.snr_db = float(np.percentile(db, 90) - np.percentile(db, 10))
    if rep.seconds < MIN_S:
        rep.warnings.append(f"Dura {rep.seconds:.1f}s: servono almeno {MIN_S:.0f}s di parlato continuo.")
    if rep.speech_ratio < 0.7:
        rep.warnings.append("Troppe pause/silenzi: scegli un tratto in cui la voce parla senza interruzioni.")
    if clipped > 0.1:
        rep.warnings.append(f"L'originale è saturato ({clipped:.2f}% di campioni al massimo): registra a volume più basso.")
    if rep.snr_db < 20:
        rep.warnings.append("Rumore di fondo/riverbero probabili (dinamica bassa): usa una registrazione più pulita.")
    return y, rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "assets" / "voice" / "monika_ref.wav")
    ap.add_argument("--start", type=float, help="secondi: inizio del tratto da usare")
    ap.add_argument("--end", type=float, help="secondi: fine del tratto da usare")
    a = ap.parse_args(argv)
    import soundfile as sf
    x, sr = load_mono(a.input)
    y, rep = process(x, sr, a.start, a.end)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(a.out), y, SR_OUT, subtype="PCM_16")
    print(f"Scritto {a.out}  ({rep.seconds:.1f}s, parlato {rep.speech_ratio:.0%}, dinamica {rep.snr_db:.0f} dB)")
    for w in rep.warnings:
        print("  ATTENZIONE:", w)
    if not rep.warnings:
        print("  Campione ottimo. Riavvia Monika: userà la voce clonata (se hardware e pacchetti lo permettono).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
