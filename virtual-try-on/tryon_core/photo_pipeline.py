"""Photo try-on: quality check -> pose -> 3:4 crop -> shirt cutout -> free HF try-on models -> demo board."""
import os, time, zipfile
from datetime import datetime
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

from .config import OUTPUT_DIR
from .utils import load_rgb, upscale_min
from .pose import create_landmarker, to_mp_image, vis
from .garment import make_clean_garment

GEMINI_PROMPT = ("Put the shirt from the second image on the person in the first image. "
                 "Keep the face, body, pose and background exactly the same. "
                 "Keep the shirt's exact color, pattern, logo and fit. Make it look like a real photo.")

POSE_LINES = [(11, 12), (11, 23), (12, 24), (23, 24), (11, 13), (13, 15), (12, 14), (14, 16)]


# ---------------------------------------------------------------- quality + pose check
def check_pose(result, img_w, img_h, min_vis=0.5):
    if not result.pose_landmarks:
        return False, ["Koi person detect nahi hua. Clear front-facing photo lein."], None
    lm = result.pose_landmarks[0]
    issues = []
    for i, n in {11: "left shoulder", 12: "right shoulder", 23: "left hip", 24: "right hip"}.items():
        p = lm[i]
        if vis(p) < min_vis:
            issues.append(f"{n} clearly visible nahi hai")
        elif not (0 <= p.x <= 1 and 0 <= p.y <= 1):
            issues.append(f"{n} frame se bahar hai")
    ls, rs, lh, rh = lm[11], lm[12], lm[23], lm[24]
    shoulder_w = abs(ls.x - rs.x) * img_w
    torso_h = abs((ls.y + rs.y) / 2 - (lh.y + rh.y) / 2) * img_h
    ratio = shoulder_w / torso_h if torso_h > 0 else 0
    if ratio < 0.5:
        issues.append("Person side/tirchha lag raha hai, seedha camera ki taraf khade hon")
    return len(issues) == 0, issues, {"shoulder_torso_ratio": round(ratio, 2)}


def validate_person_photo(landmarker, pil):
    w, h = pil.size
    gray = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2GRAY)
    brightness = float(gray.mean())
    g = gray
    if max(g.shape) > 640:      # blur ko fixed scale par naapte hain taake alag resolution mein barabar ho
        g = cv2.resize(g, None, fx=640 / max(g.shape), fy=640 / max(g.shape), interpolation=cv2.INTER_AREA)
    blur = float(cv2.Laplacian(g, cv2.CV_64F).var())
    issues = []
    if w < 512 or h < 512: issues.append("Resolution kam hai")
    if brightness < 45:    issues.append("Photo bohat dark hai")
    if brightness > 220:   issues.append("Photo bohat bright hai")
    if blur < 60:          issues.append("Photo blurry hai")
    res = landmarker.detect(to_mp_image(np.array(pil)))
    _, pose_issues, info = check_pose(res, w, h)
    issues += pose_issues
    return {"ok": not issues, "issues": issues, "brightness": round(brightness, 1),
            "blur": round(blur, 1), "pose": info, "result": res}


def draw_pose(pil, result, min_vis=0.5):
    img = np.array(pil).copy()
    h, w = img.shape[:2]
    lm = result.pose_landmarks[0]
    for a, b in POSE_LINES:
        if vis(lm[a]) > min_vis and vis(lm[b]) > min_vis:
            cv2.line(img, (int(lm[a].x * w), int(lm[a].y * h)), (int(lm[b].x * w), int(lm[b].y * h)), (0, 255, 0), 3)
    for p in lm:
        if vis(p) > min_vis:
            cv2.circle(img, (int(p.x * w), int(p.y * h)), 5, (255, 0, 0), -1)
    return Image.fromarray(img)


def _fit_box(cx, cy, bw, bh, W, H, target=3 / 4):
    """(cx,cy) ke aas-paas bw x bh ko 3:4 banao aur image ke andar rakho."""
    if bw / bh < target:
        bw = bh * target
    else:
        bh = bw / target
    if bw > W or bh > H:
        k = min(W / bw, H / bh)
        bw, bh = bw * k, bh * k
    x0 = float(np.clip(cx - bw / 2, 0, W - bw))
    y0 = float(np.clip(cy - bh / 2, 0, H - bh))
    return int(round(x0)), int(round(y0)), int(round(x0 + bw)), int(round(y0 + bh))


def to_3x4(im, result, out_w=768, out_h=1024, margin=0.10):
    """Person ko 3:4 mein crop karo: dikhne wale body points (sir se neeche tak) ka bounding box + margin.
    Try-on models 768x1024 par sabse behtar chalte hain."""
    w, h = im.size
    box = None
    if result.pose_landmarks:
        lm = result.pose_landmarks[0]
        pts = [(p.x * w, p.y * h) for p in lm if vis(p) >= 0.5]
        if len(pts) >= 4:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            top = min(ys)
            nose, sh = lm[0], (lm[11].y + lm[12].y) / 2 * h
            if vis(nose) >= 0.5:      # sir ka upri hissa landmark se upar hota hai
                top = min(top, nose.y * h - 0.9 * (sh - nose.y * h))
            x0, x1, y0, y1 = min(xs), max(xs), top, max(ys)
            bw, bh = (x1 - x0) * (1 + 2 * margin), (y1 - y0) * (1 + 2 * margin)
            if bw > 10 and bh > 10:
                box = _fit_box((x0 + x1) / 2, (y0 + y1) / 2, bw, bh, w, h)
    if box is None:               # pose nahi mila -> center crop
        box = _fit_box(w / 2, h / 2, w, h, w, h)
    return im.crop(box).resize((out_w, out_h), Image.Resampling.LANCZOS), box


# ---------------------------------------------------------------- free try-on models (Hugging Face Spaces)
def _make_client(space, token):
    """Result files project ke data_cache/ mein download hoti hain (C: drive par nahi)."""
    import tempfile
    from gradio_client import Client
    dl = tempfile.gettempdir()
    attempts = []
    if token:
        attempts += [{"hf_token": token, "download_files": dl}, {"token": token, "download_files": dl}]
    attempts += [{"download_files": dl}, {}]
    if token:
        attempts += [{"hf_token": token}, {"token": token}]
    last = None
    for kw in attempts:
        try:
            return Client(space, **kw)
        except TypeError as e:      # purane/naye gradio_client mein alag argument names
            last = e
    raise last


def _first_image(res):
    items = res if isinstance(res, (list, tuple)) else [res]
    for it in items:
        if isinstance(it, dict):
            it = it.get("path") or it.get("url")
        if isinstance(it, str) and os.path.exists(it) and it.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            return Image.open(it).convert("RGB")
    return None


def _run_idm(person_path, garment_path, token):
    from gradio_client import handle_file
    c = _make_client("yisol/IDM-VTON", token)
    return c.predict(dict={"background": handle_file(person_path), "layers": [], "composite": None},
                     garm_img=handle_file(garment_path), garment_des="a shirt",
                     is_checked=True, is_checked_crop=False, denoise_steps=30, seed=42,
                     api_name="/tryon")


PROVIDERS = {"IDM-VTON": _run_idm}


# ---------------------------------------------------------------- demo board
def make_board(panels, panel_h=700):
    try:
        font = ImageFont.load_default(size=26)
    except TypeError:
        font = ImageFont.load_default()
    pieces = []
    for title, im in panels:
        w = round(im.width * panel_h / im.height)
        pieces.append((title, im.resize((w, panel_h), Image.Resampling.LANCZOS)))
    pad, title_h = 20, 50
    total_w = sum(p.width for _, p in pieces) + pad * (len(pieces) + 1)
    board = Image.new("RGB", (total_w, panel_h + title_h + pad * 2), (255, 255, 255))
    d = ImageDraw.Draw(board)
    x = pad
    for title, im in pieces:
        d.text((x, pad), title, fill=(30, 30, 30), font=font)
        board.paste(im, (x, pad + title_h))
        x += im.width + pad
    return board


# ---------------------------------------------------------------- full pipeline
def run_photo_tryon(person_path, shirt_path, use_cutout=True, hf_token=None, providers=("IDM-VTON",),
                    log=print, confirm=None):
    """Poora photo pipeline. confirm(issues)->bool: photo mein problem ho to HF quota kharch karne se pehle puchta hai.
    Cancel hone par None return hota hai, warna dict (out_dir, board, results, steps, report...)."""
    hf_token = hf_token or os.environ.get("HF_TOKEN") or None
    out_dir = OUTPUT_DIR / datetime.now().strftime("photo_%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)

    log("1/6  Images tayyar ho rahi hain...")
    person_raw, shirt_raw = load_rgb(person_path), load_rgb(shirt_path)
    if min(person_raw.size) < 500:
        log(f"  ! Person photo chhoti hai {person_raw.size} - result kamzor aa sakta hai")
    if min(shirt_raw.size) < 400:
        log(f"  ! Shirt photo chhoti hai {shirt_raw.size} - result kamzor aa sakta hai")
    person_prepared = upscale_min(person_raw, 768, 1024)
    shirt_prepared = upscale_min(shirt_raw, 768, 768)

    log("2/6  Pose model load ho raha hai (pehli baar download hoga)...")
    landmarker = create_landmarker("heavy", video=False, log=log)

    log("3/6  Photo quality + pose check...")
    report = validate_person_photo(landmarker, person_prepared)
    log("  " + ("Photo usable hai" if report["ok"] else "Issues: " + "; ".join(report["issues"])))
    if not report["ok"] and confirm is not None and not confirm(report["issues"]):
        log("Cancel kiya. Behtar photo ke saath dobara try karo (camera capture use karo).")
        try:
            out_dir.rmdir()
        except OSError:
            pass
        return None

    steps = []
    if report["result"].pose_landmarks:
        pose_img = draw_pose(person_prepared, report["result"])
        pose_img.save(out_dir / "pose_check.jpg", quality=92)
        steps.append(("1. Pose check", pose_img))
        log(f"  Saved: {out_dir / 'pose_check.jpg'}")
    else:
        log("  ! Pose detect nahi hua, isliye pose_check.jpg nahi bani (photo mein poori body/kandhe dikhne chahiye)")

    log("4/6  Person ko 3:4 crop kar raha hoon...")
    person_final, box = to_3x4(person_prepared, report["result"])
    person_path_final = out_dir / "person_final.jpg"
    person_final.save(person_path_final, quality=95)
    steps.append(("2. Person 3:4 crop", person_final))
    log(f"  Saved: {person_path_final}")

    log("5/6  Shirt ka cutout bana raha hoon (pehli baar U2-Net model download hota hai)...")
    garment = make_clean_garment(shirt_prepared, use_cutout=use_cutout)
    garment_path_final = out_dir / "garment_final.jpg"
    garment.save(garment_path_final, quality=95)
    steps.append(("3. Shirt cutout", garment))
    log(f"  Saved: {garment_path_final}")

    log("6/6  Try-on models chal rahe hain (free Hugging Face Spaces, 1-3 min lag sakte hain)...")
    results = {}
    for name in providers:
        fn = PROVIDERS[name]
        for attempt in (1, 2):
            try:
                t0 = time.time()
                img = _first_image(fn(str(person_path_final), str(garment_path_final), hf_token))
                if img is None:
                    raise RuntimeError("Result mein image nahi mili")
                results[name] = img
                img.save(out_dir / f"tryon_{name}.jpg", quality=95)
                log(f"  OK  {name} ({time.time() - t0:.0f}s)")
                break
            except Exception as e:
                log(f"  X   {name} attempt {attempt} fail: {str(e)[:200]}")
                time.sleep(3)

    fallback_zip = None
    if not results:
        fallback_zip = out_dir / "gemini_inputs.zip"
        with zipfile.ZipFile(fallback_zip, "w") as z:
            z.write(person_path_final, "person.jpg")
            z.write(garment_path_final, "shirt.jpg")
        head = "\nGemini mode: photos tayyar hain." if not providers else "\nKoi free model nahi chala. Fallback taiyar hai."
        log(f"{head}\n  1) gemini.google.com kholo\n  2) Pehle person_final.jpg, phir garment_final.jpg upload karo "
            f"(folder: {out_dir})\n  3) Ye prompt paste karo:\n\nPROMPT: {GEMINI_PROMPT}\n")

    panels = [("Customer photo", person_final), ("Shirt", garment)] + \
             [(f"Try-on: {n}", im) for n, im in results.items()]
    board = make_board(panels)
    board_path = out_dir / "demo_board.png"
    board.save(board_path)
    log(f"\nTayyar! Saved in: {out_dir}")

    steps += [(f"4. Try-on: {n}", im) for n, im in results.items()]
    steps.append(("Final board", board))
    return {"out_dir": out_dir, "board": board_path, "board_img": board, "steps": steps, "results": results,
            "report": {k: v for k, v in report.items() if k != "result"}, "fallback_zip": fallback_zip}
