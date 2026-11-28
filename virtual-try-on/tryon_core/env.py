"""Tiny .env loader so DECART_API_KEY / HF_TOKEN work on every OS without extra packages."""
import os
from pathlib import Path


def load_env(path=None):
    path = Path(path or Path(__file__).resolve().parent.parent / ".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if v:
            os.environ.setdefault(k, v)
