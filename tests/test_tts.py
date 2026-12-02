import numpy as np
import pytest
import soundfile as sf

from monika.hardware import Gpu, HardwareInfo
from monika.tts import Speaker, ref_problem


class Eng:
    def __init__(self, name, ext, fail=False):
        self.name, self.ext, self.fail, self.texts = name, ext, fail, []

    def synth(self, text, out):
        self.texts.append(text)
        if self.fail:
            raise RuntimeError("boom")
        out.write_bytes(b"audio")
        return out


def cfg(engine="auto", ref="assets/voice/monika_ref.wav"):
    return {"tts": {"engine": engine, "edge_voice": "v", "ref_wav": ref, "max_chars": 200, "language_id": "it"}}


BIG = HardwareInfo(ram_gb=32, gpus=[Gpu("RTX", 12)])
NONE = HardwareInfo(ram_gb=16)


def wav(path, seconds):
    sf.write(str(path), np.zeros(int(24000 * seconds), dtype="float32"), 24000)


def test_no_gpu_uses_edge_and_says_why(tmp_path):
    e = Eng("edge", ".mp3")
    s = Speaker(cfg(), tmp_path, hw=NONE, edge=e)
    p = s.speak("[SMILE] Ciao `x` https://a.b")
    assert p.suffix == ".mp3" and e.texts == ["Ciao x un link"] and "GPU" in s.status


def test_gpu_but_no_reference_waits_with_edge(tmp_path):
    s = Speaker(cfg(), tmp_path, hw=BIG, edge=Eng("edge", ".mp3"))
    assert s.clone is None and "monika_ref.wav" in s.status


def test_short_reference_is_rejected(tmp_path):
    wav(tmp_path / "r.wav", 1.0)
    assert "1.0s" in ref_problem(tmp_path / "r.wav")
    wav(tmp_path / "ok.wav", 8.0)
    assert ref_problem(tmp_path / "ok.wav") is None


def test_gpu_reference_but_package_missing_falls_back(tmp_path):
    (tmp_path / "assets/voice").mkdir(parents=True)
    wav(tmp_path / "assets/voice/monika_ref.wav", 8)
    s = Speaker(cfg(), tmp_path, hw=BIG, edge=Eng("edge", ".mp3"))
    assert s.clone is None and "non installato" in s.status       # chatterbox isn't installed in tests


def test_clone_used_when_ready_and_falls_back_on_failure(tmp_path):
    clone, edge = Eng("chatterbox", ".wav"), Eng("edge", ".mp3")
    s = Speaker(cfg(), tmp_path, hw=BIG, edge=edge, clone=clone)
    assert s.speak("Ciao a te").suffix == ".wav"
    clone.fail = True
    assert s.speak("Ancora").suffix == ".mp3" and "fallito" in s.status
    clone.fail = False
    assert s.speak("E ora?").suffix == ".mp3"                      # stays on the fallback once the clone broke


def test_nothing_speakable_and_total_failure(tmp_path):
    e = Eng("edge", ".mp3")
    s = Speaker(cfg(), tmp_path, hw=NONE, edge=e)
    assert s.speak("[SMILE] ```print(1)```") is None and e.texts == []
    e.fail = True
    assert s.speak("ciao") is None and "non disponibile" in s.status


def test_edge_forced_in_config(tmp_path):
    s = Speaker(cfg("edge"), tmp_path, hw=BIG, edge=Eng("edge", ".mp3"))
    assert s.clone is None and "config" in s.status
