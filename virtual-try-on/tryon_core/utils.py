import urllib.request
from PIL import Image, ImageOps

from .config import MODELS_DIR, POSE_URL


def load_rgb(path):
    """Image kholo, phone ki EXIF rotation seedhi karo, RGB banao."""
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def upscale_min(im, min_w, min_h):
    """Chhoti image ko model ke munasib minimum size tak bara karo."""
    w, h = im.size
    scale = max(min_w / w, min_h / h)
    if scale > 1:
        im = im.resize((round(w * scale), round(h * scale)), Image.Resampling.LANCZOS)
    return im


def ensure_pose_model(variant="full", log=print):
    """MediaPipe pose model (.task) models/ folder mein na ho to download karo."""
    path = MODELS_DIR / f"pose_landmarker_{variant}.task"
    if path.exists() and path.stat().st_size > 1_000_000:
        return path
    url = POSE_URL.format(variant=variant)
    log(f"Pose model ({variant}) download ho raha hai... (sirf pehli baar)")
    tmp = path.with_suffix(".part")
    try:
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(path)
    except Exception as e:
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError(
            f"Pose model download nahi hua: {e}\n"
            f"Internet check karo, ya yeh file browser se download karke is naam se rakh do:\n"
            f"  URL : {url}\n  Save: {path}") from e
    log(f"Pose model ready ({path.stat().st_size / 1024**2:.1f} MB)")
    return path
