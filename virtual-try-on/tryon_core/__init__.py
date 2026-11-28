"""AI Virtual Try-On - core modules (guided camera capture + AI photo try-on)."""
# Sab bhaari files (models, temp, cache) project folder ke andar jaati hain, C: drive par nahi.
# Optional: TRYON_CACHE_DIR environment variable se koi bhi dusra folder/drive chun sakte ho.
import os
import tempfile
from pathlib import Path

_BASE = Path(os.environ.get("TRYON_CACHE_DIR") or Path(__file__).resolve().parent.parent / "data_cache")
_DIRS = {"rembg": _BASE / "rembg", "hf": _BASE / "hf", "tmp": _BASE / "tmp", "xdg": _BASE / "xdg"}
for _d in _DIRS.values():
    _d.mkdir(parents=True, exist_ok=True)

os.environ["U2NET_HOME"] = str(_DIRS["rembg"])      # rembg (U2-Net model)
os.environ["HF_HOME"] = str(_DIRS["hf"])            # Hugging Face cache
os.environ["GRADIO_TEMP_DIR"] = str(_DIRS["tmp"])   # gradio temp files
os.environ["XDG_CACHE_HOME"] = str(_DIRS["xdg"])
os.environ["MPLCONFIGDIR"] = str(_DIRS["xdg"])
for _v in ("TMP", "TEMP", "TMPDIR"):
    os.environ[_v] = str(_DIRS["tmp"])
tempfile.tempdir = str(_DIRS["tmp"])
