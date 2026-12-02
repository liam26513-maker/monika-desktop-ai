"""Speech synthesis. Local zero-shot cloning (Chatterbox / XTTS-v2) when hardware + reference sample allow,
otherwise edge-tts (it-IT-IsabellaNeural) so the app always speaks. Text is cleaned before synthesis."""
from __future__ import annotations

import asyncio
import importlib.util
import os
import threading
import time
import uuid
from pathlib import Path

from .hardware import HardwareInfo, detect, recommend
from .textproc import clean_for_speech

MIN_REF_SECONDS = 3.0


class EdgeEngine:
    name, ext = "edge", ".mp3"

    def __init__(self, voice: str, rate: str = "+0%"):
        self.voice, self.rate = voice, rate

    def synth(self, text: str, out: Path) -> Path:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, self.voice, rate=self.rate).save(str(out)))
        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError("edge-tts ha prodotto un file vuoto")
        return out


class ChatterboxEngine:
    """Chatterbox Multilingual: zero-shot cloning from one 6-10 s sample, Italian supported."""
    name, ext = "chatterbox", ".wav"

    def __init__(self, ref: Path, language_id: str = "it"):
        self.ref, self.lang, self.model = ref, language_id, None

    def load(self) -> None:
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        self.model = ChatterboxMultilingualTTS.from_pretrained(device="cuda" if torch.cuda.is_available() else "cpu")

    def synth(self, text: str, out: Path) -> Path:
        import soundfile as sf
        wav = self.model.generate(text, language_id=self.lang, audio_prompt_path=str(self.ref))
        sf.write(str(out), wav.squeeze().detach().cpu().numpy(), self.model.sr)
        return out


class XttsEngine:
    """Coqui XTTS-v2 (CPML licence: non-commercial). Needs tts.xtts_license_accepted = true in config.json."""
    name, ext = "xtts", ".wav"

    def __init__(self, ref: Path, language_id: str = "it", accept_license: bool = False):
        self.ref, self.lang, self.accept, self.model = ref, language_id, accept_license, None

    def load(self) -> None:
        if not self.accept:
            raise RuntimeError("XTTS richiede di accettare la licenza CPML: imposta tts.xtts_license_accepted=true")
        os.environ["COQUI_TOS_AGREED"] = "1"
        import torch
        from TTS.api import TTS
        self.model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to("cuda" if torch.cuda.is_available() else "cpu")

    def synth(self, text: str, out: Path) -> Path:
        self.model.tts_to_file(text=text, speaker_wav=str(self.ref), language=self.lang, file_path=str(out))
        return out


def ref_problem(ref: Path) -> str | None:
    """None if the reference sample is usable, else a short Italian reason."""
    if not ref.exists():
        return f"manca {ref.name} in assets/voice/"
    try:
        import soundfile as sf
        info = sf.info(str(ref))
        if info.duration < MIN_REF_SECONDS:
            return f"{ref.name} dura solo {info.duration:.1f}s (servono 6-10s)"
    except Exception as e:  # noqa: BLE001
        return f"{ref.name} non leggibile ({e})"
    return None


class Speaker:
    def __init__(self, cfg: dict, root: Path, hw: HardwareInfo | None = None, edge=None, clone=None):
        self.cfg, self.root = cfg["tts"], Path(root)
        self.hw = hw or detect()
        self.out_dir = self.root / "data" / "tts_cache"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._purge()
        self.edge = edge or EdgeEngine(self.cfg["edge_voice"], self.cfg.get("edge_rate", "+0%"))
        self.clone, self.clone_ready, self.clone_failed = clone, clone is not None, False
        self.status = "edge-tts (Isabella)"
        self._lock = threading.Lock()
        if clone is None:
            self._select_clone()

    def _purge(self) -> None:
        for f in self.out_dir.glob("*"):
            try:
                if time.time() - f.stat().st_mtime > 86400:
                    f.unlink()
            except OSError:
                pass

    def _select_clone(self) -> None:
        want = self.cfg.get("engine", "auto")
        if want == "edge":
            self.status = "edge-tts (scelto in config)"
            return
        rec = recommend(self.hw)
        kind = rec.engine if want == "auto" else want
        if kind == "edge":
            self.status = f"edge-tts · {rec.reason}"
            return
        ref = self.root / self.cfg["ref_wav"]
        problem = ref_problem(ref)
        if problem:
            self.status = f"edge-tts · voce clonata in attesa: {problem}"
            return
        pkg = {"chatterbox": "chatterbox", "xtts": "TTS"}.get(kind)
        if pkg is None or importlib.util.find_spec(pkg) is None:
            self.status = f"edge-tts · pacchetto '{pkg}' non installato (vedi README, installazione voce)"
            return
        lang = self.cfg.get("language_id", "it")
        self.clone = (ChatterboxEngine(ref, lang) if kind == "chatterbox"
                      else XttsEngine(ref, lang, self.cfg.get("xtts_license_accepted", False)))
        self.status = f"{kind}: caricamento del modello… (intanto uso edge-tts)"

    def preload(self, on_done=None) -> None:
        """Load the heavy cloning model in the background; utterances use edge-tts until it is ready."""
        if self.clone is None or self.clone_ready:
            return

        def work():
            try:
                self.clone.load()
                self.clone_ready = True
                self.status = f"{self.clone.name} · voce clonata da {Path(self.cfg['ref_wav']).name}"
            except Exception as e:  # noqa: BLE001
                self.clone_failed = True
                self.status = f"edge-tts · cloning non disponibile ({type(e).__name__}: {e})"
            if on_done:
                on_done(self.status)
        threading.Thread(target=work, daemon=True, name="tts-preload").start()

    def speak(self, text: str) -> Path | None:
        """Synthesize to a file and return its path (None if there is nothing to say / no engine works)."""
        clean = clean_for_speech(text, self.cfg.get("max_chars", 420))
        if len(clean) < 2:
            return None
        base = self.out_dir / uuid.uuid4().hex
        with self._lock:
            if self.clone and self.clone_ready and not self.clone_failed:
                try:
                    return self.clone.synth(clean, base.with_suffix(self.clone.ext))
                except Exception as e:  # noqa: BLE001 - never leave her mute: fall back
                    self.clone_failed = True
                    self.status = f"edge-tts · cloning fallito a runtime ({type(e).__name__}: {e})"
            try:
                return self.edge.synth(clean, base.with_suffix(self.edge.ext))
            except Exception as e:  # noqa: BLE001
                self.status = f"voce non disponibile ({type(e).__name__}: controlla la rete)"
                return None
