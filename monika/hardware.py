"""Hardware probe + voice-engine recommendation.  `python -m monika.hardware` prints a report."""
from __future__ import annotations

import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field


@dataclass
class Gpu:
    name: str
    vram_gb: float


@dataclass
class HardwareInfo:
    os: str = ""
    python: str = ""
    cpu_threads: int = 0
    ram_gb: float = 0.0
    gpus: list[Gpu] = field(default_factory=list)
    packages: dict[str, bool] = field(default_factory=dict)

    @property
    def best_vram(self) -> float:
        return max((g.vram_gb for g in self.gpus), default=0.0)


@dataclass
class Recommendation:
    engine: str   # "chatterbox" | "xtts" | "edge"
    reason: str


def _nvidia_gpus() -> list[Gpu]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, check=True).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    gpus = []
    for line in out.strip().splitlines():
        name, _, mem = line.rpartition(",")
        try:
            gpus.append(Gpu(name.strip(), round(float(mem) / 1024, 1)))
        except ValueError:
            continue
    return gpus


def detect() -> HardwareInfo:
    import os
    try:
        import psutil
        ram = round(psutil.virtual_memory().total / 1024**3, 1)
    except Exception:  # noqa: BLE001
        ram = 0.0
    pk = {n: importlib.util.find_spec(n) is not None
          for n in ("PySide6", "torch", "chatterbox", "TTS", "edge_tts", "pyautogui", "google.genai", "anthropic")
          if "." not in n or importlib.util.find_spec(n.split(".")[0]) is not None}
    return HardwareInfo(os=f"{platform.system()} {platform.release()}", python=platform.python_version(),
                        cpu_threads=os.cpu_count() or 0, ram_gb=ram, gpus=_nvidia_gpus(), packages=pk)


def recommend(info: HardwareInfo) -> Recommendation:
    """Pick the local cloning engine with acceptable latency, else the instant fallback (edge-tts)."""
    v = info.best_vram
    if v >= 6 and info.ram_gb >= 12:
        return Recommendation("chatterbox", f"GPU NVIDIA con {v:g} GB di VRAM: Chatterbox Multilingual gira in tempo quasi reale.")
    if v >= 4:
        return Recommendation("xtts", f"GPU NVIDIA con {v:g} GB di VRAM: XTTS-v2 entra in memoria con buona velocità "
                                      "(Chatterbox sarebbe al limite).")
    if info.gpus:
        return Recommendation("edge", "GPU NVIDIA troppo piccola (<4 GB di VRAM) per il cloning fluido: uso edge-tts.")
    return Recommendation("edge", "Nessuna GPU NVIDIA/CUDA: il cloning su CPU impiega diversi secondi per frase. "
                                  "Uso edge-tts (istantaneo). Se vuoi provarlo lo stesso: tts.engine = \"xtts\" in config.json.")


def report(info: HardwareInfo | None = None) -> str:
    info = info or detect()
    rec = recommend(info)
    gpu = ", ".join(f"{g.name} ({g.vram_gb:g} GB)" for g in info.gpus) or "nessuna GPU NVIDIA rilevata"
    pk = "\n".join(f"    {'OK ' if ok else '-- '}{n}" for n, ok in info.packages.items())
    return (f"Sistema : {info.os}\nPython  : {info.python}\nCPU     : {info.cpu_threads} thread\n"
            f"RAM     : {info.ram_gb:g} GB\nGPU     : {gpu}\nPacchetti:\n{pk}\n\n"
            f"Motore vocale consigliato: {rec.engine}\n  -> {rec.reason}")


if __name__ == "__main__":
    info = detect()
    if "--json" in sys.argv:
        print(json.dumps({**asdict(info), "recommendation": asdict(recommend(info))}, indent=2))
    else:
        print(report(info))
