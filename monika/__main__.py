"""Entry point:  python -m monika   (or run.bat)"""
from __future__ import annotations

import argparse
import sys

from .config import ROOT, load_config, load_env


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="monika", description="Monika Desktop AI")
    ap.add_argument("--check", action="store_true", help="show hardware report and voice engine recommendation, then exit")
    a = ap.parse_args(argv)
    load_env()
    if a.check:
        from .hardware import report
        print(report())
        return 0
    cfg = load_config()
    from . import autostart
    if autostart.supported() and autostart.is_enabled():
        autostart.set_enabled(True, ROOT)   # refresh an entry written by an older version

    from PySide6.QtWidgets import QApplication
    from .assistant import build_assistant
    from .tts import Speaker
    from .ui import MonikaWindow

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # lives in the tray
    assistant = build_assistant(cfg)
    has_keys = bool(assistant.router.gemini or assistant.router.claude)   # API keys or the `claude` CLI login
    win = MonikaWindow(cfg, assistant, Speaker(cfg, ROOT), ROOT, has_keys=has_keys)
    app.aboutToQuit.connect(win.shutdown)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
