from PIL import Image, ImageOps



_session = None


def _remove_bg(im_rgba):
    """U2-Net (~170MB, pehli baar khud download hota hai). Naya rembg default mein 1GB ka model leta hai,
    isliye 'u2net' explicitly chuna hai (notebook jaisa)."""
    global _session
    from rembg import remove, new_session
    if _session is None:
        _session = new_session("u2net")
    return remove(im_rgba, session=_session)


def make_clean_garment(im, out_w=768, out_h=1024, fill=0.92, pad=0.06, use_cutout=True):
    """Shirt ka background hatao -> safed background par 3:4 (768x1024) image (try-on model input)."""
    if not use_cutout:
        return ImageOps.pad(im, (out_w, out_h), method=Image.Resampling.LANCZOS, color=(255, 255, 255))
    cut = _remove_bg(im.convert("RGBA"))
    bbox = cut.split()[-1].point(lambda a: 255 if a > 20 else 0).getbbox()
    if bbox is None:
        return ImageOps.pad(im, (out_w, out_h), method=Image.Resampling.LANCZOS, color=(255, 255, 255))
    x0, y0, x1, y1 = bbox
    pw, ph = int((x1 - x0) * pad), int((y1 - y0) * pad)
    cut = cut.crop((max(0, x0 - pw), max(0, y0 - ph), min(cut.width, x1 + pw), min(cut.height, y1 + ph)))
    scale = min(out_w * fill / cut.width, out_h * fill / cut.height)
    cut = cut.resize((max(1, round(cut.width * scale)), max(1, round(cut.height * scale))),
                     Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (out_w, out_h), (255, 255, 255))
    canvas.paste(cut, ((out_w - cut.width) // 2, (out_h - cut.height) // 2), cut.split()[-1])
    return canvas


def prepare_reference_png(path, use_cutout=True, log=print):
    """Decart live try-on ke liye shirt ki saaf reference image (PNG bytes, 768x1024, plain background).
    Cutout ek baar banta hai aur outputs/cache mein save rehta hai."""
    import hashlib, io
    from pathlib import Path
    from .config import CACHE_DIR
    from .utils import load_rgb, upscale_min
    path = Path(path)
    key = hashlib.sha1(path.read_bytes() + (b"1" if use_cutout else b"0")).hexdigest()[:16]
    cache = CACHE_DIR / f"decart_ref_{key}.png"
    if cache.exists():
        return cache.read_bytes()
    log("Shirt ki reference image bana raha hoon (pehli baar thora time lagta hai)...")
    im = make_clean_garment(upscale_min(load_rgb(path), 768, 768), use_cutout=use_cutout)
    buf = io.BytesIO(); im.save(buf, "PNG")
    cache.write_bytes(buf.getvalue())
    return buf.getvalue()
