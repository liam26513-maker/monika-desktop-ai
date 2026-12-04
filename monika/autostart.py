"""Start-with-Windows toggle via a script in the per-user Startup folder (no admin needed).

The old Run registry value is still read and removed: on this PC Windows silently skipped it at logon (no boot.log ever
appeared), while Startup-folder scripts do run.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "MonikaDesktopAI"


def supported() -> bool:
    return sys.platform == "win32"


def _script() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / f"{NAME}.vbs"


def _registry_has() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            winreg.QueryValueEx(k, NAME)
        return True
    except OSError:
        return False


def is_enabled() -> bool:
    return supported() and (_script().exists() or _registry_has())


def set_enabled(on: bool, root: Path) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        try:
            winreg.DeleteValue(k, NAME)   # never both: she would start twice
        except FileNotFoundError:
            pass
    s = _script()
    if on:
        s.parent.mkdir(parents=True, exist_ok=True)
        # window style 0 = hidden; run.bat "boot" waits for desktop and network and writes data\boot.log
        s.write_text(f'CreateObject("WScript.Shell").Run """{Path(root) / "run.bat"}"" boot", 0, False\r\n', encoding="utf-8")
    else:
        s.unlink(missing_ok=True)
