"""Monika's senses: every monitor, what the PC is playing, the room (microphone) and the webcam.

Everything is captured only when asked, kept in memory (never written to disk) and sent to Gemini to be understood.
"""
from __future__ import annotations

import io
import re
import sys
import time
import wave

KINDS = ("schermi", "audio_pc", "microfono", "webcam")
DEFAULTS = {"enabled": False, "min_min": 6, "max_min": 14, "listen_s": 12}
_ALIASES = {"schermo": "schermi", "screen": "schermi", "audio": "audio_pc", "pc": "audio_pc", "mic": "microfono",
            "orecchie": "microfono", "camera": "webcam", "videocamera": "webcam"}


def parse_kinds(text: str) -> list[str]:
    """Model-written list -> known senses (anything else is dropped)."""
    out = []
    for w in re.split(r"[,;+\s]+", (text or "").lower()):
        w = _ALIASES.get(w, w)
        if w in KINDS and w not in out:
            out.append(w)
    return out


def screens() -> list[bytes]:
    """One JPEG per monitor, primary first."""
    from PIL import ImageGrab

    from .tools import ToolBox
    if sys.platform != "win32":
        return []
    import win32api
    mons = [win32api.GetMonitorInfo(h) for h, _dc, _r in win32api.EnumDisplayMonitors()]
    mons.sort(key=lambda m: not m["Flags"] & 1)   # MONITORINFOF_PRIMARY
    return [ToolBox._fit_jpeg(ImageGrab.grab(bbox=m["Monitor"], all_screens=True).convert("RGB"))[0] for m in mons]


def _wav(pcm: bytes, channels: int, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def is_silent(pcm: bytes, threshold: int = 150) -> bool:
    import numpy as np
    d = np.frombuffer(pcm, np.int16)
    return d.size == 0 or int(np.abs(d).max()) < threshold


def listen(kind: str, seconds: float) -> bytes | None:
    """WAV of the default microphone ('microfono') or of what the default speakers play ('audio_pc'); None if silent."""
    import pyaudiowpatch as pa
    p = pa.PyAudio()
    try:
        dev = p.get_default_wasapi_loopback() if kind == "audio_pc" else p.get_default_input_device_info()
        channels, rate, chunks = dev["maxInputChannels"], int(dev["defaultSampleRate"]), []

        def cb(data, _n, _t, _s):
            chunks.append(data)
            return None, pa.paContinue

        # callback mode on purpose: a loopback delivers nothing while the PC is silent, and a blocking read would hang
        stream = p.open(format=pa.paInt16, channels=channels, rate=rate, input=True, input_device_index=dev["index"],
                        stream_callback=cb)
        time.sleep(seconds)
        stream.stop_stream()
        stream.close()
    finally:
        p.terminate()
    pcm = b"".join(chunks)
    return None if is_silent(pcm) else _wav(pcm, channels, rate)


def webcam_shot(parent, done, warmup_ms: int = 1500, timeout_ms: int = 7000) -> None:
    """Take one webcam frame without blocking the UI, then call done(jpeg or None). Must run on the Qt main thread."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QTimer
    from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink
    device = QMediaDevices.defaultVideoInput()
    if device.isNull():
        done(None)
        return
    cam, session, sink = QCamera(device, parent), QMediaCaptureSession(parent), QVideoSink(parent)
    session.setCamera(cam)
    session.setVideoSink(sink)
    start, finished = time.monotonic(), []

    def finish(jpeg):
        if finished:
            return
        finished.append(True)
        cam.stop()          # the webcam light goes off as soon as the frame is taken
        for o in (session, sink, cam):
            o.deleteLater()
        done(jpeg)

    def frame(f):
        if finished or time.monotonic() - start < warmup_ms / 1000:   # first frames are dark (auto exposure)
            return
        img = f.toImage()
        if img.isNull():
            return
        img = img.scaled(1280, 1280, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "JPEG", 80)
        finish(bytes(data))

    sink.videoFrameChanged.connect(frame)
    QTimer.singleShot(timeout_ms, lambda: finish(None))
    cam.start()
