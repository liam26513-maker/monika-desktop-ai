import numpy as np
import soundfile as sf

from conftest import load_script

pv = load_script("prepare_voice")

SR = 44100


def speechy(seconds, sr=SR, amp=0.3, noise=0.0003):
    t = np.arange(int(seconds * sr)) / sr
    env = (np.sin(2 * np.pi * 3 * t) > -0.6).astype(float)         # syllable-like on/off bursts
    x = amp * env * np.sin(2 * np.pi * 180 * t) + noise * np.random.default_rng(0).standard_normal(len(t))
    return x.astype(np.float32)


def test_long_noisy_input_becomes_10s_mono_24k_peak_minus3db(tmp_path):
    x = np.concatenate([np.zeros(SR), speechy(20), np.zeros(SR)])
    y, rep = pv.process(x, SR)
    assert abs(rep.seconds - 10) < 0.1
    assert abs(20 * np.log10(np.abs(y).max()) + 3) < 0.1
    assert not rep.warnings


def test_silence_trimmed_and_short_clip_warned():
    x = np.concatenate([np.zeros(SR * 2), speechy(3), np.zeros(SR * 2)])
    y, rep = pv.process(x, SR)
    assert 3 < rep.seconds < 4 and any("almeno" in w for w in rep.warnings)


def test_clipping_and_noise_are_flagged():
    x = np.clip(speechy(8, amp=2.0, noise=0.2), -1, 1)
    _y, rep = pv.process(x, SR)
    assert rep.clipped_pct > 0.1 and any("saturato" in w for w in rep.warnings)


def test_manual_cut_and_cli_roundtrip(tmp_path):
    src, out = tmp_path / "in.wav", tmp_path / "out.wav"
    sf.write(str(src), np.concatenate([speechy(5), speechy(9)]), SR)
    assert pv.main([str(src), "--out", str(out), "--start", "5", "--end", "14"]) == 0
    info = sf.info(str(out))
    assert info.samplerate == 24000 and info.channels == 1 and info.subtype == "PCM_16" and 8.5 < info.duration < 10.1
