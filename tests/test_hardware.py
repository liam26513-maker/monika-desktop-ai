from monika.hardware import Gpu, HardwareInfo, recommend


def hw(vram=None, ram=32):
    return HardwareInfo(ram_gb=ram, gpus=[Gpu("NVIDIA X", vram)] if vram else [])


def test_big_gpu_gets_chatterbox():
    assert recommend(hw(12)).engine == "chatterbox"


def test_mid_gpu_gets_xtts():
    assert recommend(hw(4.5)).engine == "xtts"


def test_small_or_no_gpu_gets_edge():
    assert recommend(hw(2)).engine == "edge"
    assert recommend(hw(None)).engine == "edge"


def test_big_gpu_but_little_ram_downgrades():
    assert recommend(hw(8, ram=8)).engine == "xtts"
