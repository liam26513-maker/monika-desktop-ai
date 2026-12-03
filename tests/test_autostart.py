import sys
import types
from pathlib import Path

from monika import autostart


def fake_winreg(store):
    m = types.ModuleType("winreg")
    m.HKEY_CURRENT_USER, m.KEY_SET_VALUE, m.REG_SZ = 1, 2, 3

    class K:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    m.OpenKey = lambda *a, **k: K()

    def query(k, name):
        if name not in store:
            raise FileNotFoundError(name)
        return store[name], 3
    m.QueryValueEx = query
    m.SetValueEx = lambda k, n, _r, _t, v: store.__setitem__(n, v)

    def delete(k, name):
        if name not in store:
            raise FileNotFoundError(name)
        del store[name]
    m.DeleteValue = delete
    return m


def test_toggle_roundtrip(monkeypatch):
    store = {}
    monkeypatch.setitem(sys.modules, "winreg", fake_winreg(store))
    monkeypatch.setattr(autostart, "supported", lambda: True)
    assert not autostart.is_enabled()
    autostart.set_enabled(True, Path("C:/Monika"))
    assert autostart.is_enabled() and store[autostart.NAME].endswith('run.bat" boot')
    autostart.set_enabled(False, Path("C:/Monika"))
    autostart.set_enabled(False, Path("C:/Monika"))      # idempotent
    assert not autostart.is_enabled()


def test_unsupported_platform_is_a_noop(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert not autostart.supported() and not autostart.is_enabled()
