"""Tiny Windows probes used for Monika's initiative: user idle time, fullscreen app in front, elevation. Safe no-ops elsewhere."""
from __future__ import annotations

import sys


def idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input (0.0 when unknown)."""
    if sys.platform != "win32":
        return 0.0
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0.0, ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0)


def foreground_is_fullscreen() -> bool:
    """True when the window in front covers a whole monitor (game, video, presentation): stay quiet then."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return False
    cls = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):   # the desktop itself
        return False
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
    mon = u.MonitorFromWindow(hwnd, 2)   # MONITOR_DEFAULTTONEAREST
    if not u.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom


def foreground_title() -> str:
    """Title of the window in front ('' when unknown). Used only for local matching."""
    if sys.platform != "win32":
        return ""
    import ctypes
    u = ctypes.windll.user32
    hwnd = u.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    return buf.value if hwnd and u.GetWindowTextW(hwnd, buf, 256) else ""


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False
