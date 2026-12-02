"""Config: config.default.json deep-merged with the user's config.json; keys from .env / environment."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_CONFIG = ROOT / "config.json"


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_env(path: Path | None = None) -> None:
    """Tiny .env reader (KEY=VALUE, # comments). Real environment variables win."""
    p = path or ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v:
            os.environ.setdefault(k.strip(), v)


def load_config(root: Path = ROOT) -> dict:
    cfg = json.loads((root / "config.default.json").read_text(encoding="utf-8"))
    user = root / "config.json"
    if user.exists():
        try:
            cfg = _deep_merge(cfg, json.loads(user.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass  # a broken hand-edit must not stop the app; defaults apply
    return cfg


def save_user_setting(path: list[str], value, root: Path = ROOT) -> None:
    """Persist one setting (e.g. ['mode']) into config.json without touching the rest."""
    f = root / "config.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except json.JSONDecodeError:
        data = {}
    cur = data
    for key in path[:-1]:
        cur = cur.setdefault(key, {})
    cur[path[-1]] = value
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)


def resolve(cfg_path: str, root: Path = ROOT) -> Path:
    p = Path(cfg_path)
    return p if p.is_absolute() else root / p
