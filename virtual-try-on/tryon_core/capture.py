"""Camera se photo capture - guided (pose check live) + countdown + burst (sabse sharp photo chunta hai).

Yeh live shirt tracking nahi hai. MediaPipe sirf yeh batane ke liye chalta hai ki aap sahi position mein ho,
taake try-on model ko best input photo mile.
"""
import os, time, math
from datetime import datetime
import numpy as np
import cv2

from .config import OUTPUT_DIR
from .pose import create_landmarker, to_mp_image, vis

WIN = "Photo Capture - Virtual Try-On"
MIN_VIS = 0.5
HOLD_OK = 1.5      # itni der sab sahi rahe to countdown khud shuru
COUNTDOWN = 3
BURST = 8          # itni photos lekar sabse sharp chunte hain


def guide_box(W, H):
    """Frame ke center mein maximal 3:4 box - try-on ke liye jo hissa crop hoga."""
    target = 3 / 4
    if W / H > target:
        gh, gw = H, H * target
    else:
        gw, gh = W, W / target
    x0, y0 = (W - gw) / 2, (H - gh) / 2
    return int(x0), int(y0), int(x0 + gw), int(y0 + gh)


def evaluate(lm, W, H, brightness):
    """Issues ki list return karta hai (khali list = photo lene ke liye perfect)."""
    issues = []
    if brightness < 55:
        issues.append("Roshni kam hai - light ke saamne aao")
    elif brightness > 215:
        issues.append("Bohat bright hai - khidki/direct light se hato")
    if lm is None:
        return ["Camera ke saamne seedhe khade ho (sir se kamar tak frame mein)"] + issues

    need = {0: "sir", 11: "left kandha", 12: "right kandha", 23: "left hip", 24: "right hip"}
    missing = [n for i, n in need.items() if vis(lm[i]) < MIN_VIS]
    if missing:
        return ["Nazar nahi aa raha: " + ", ".join(missing) + " - thoda peeche jao"] + issues

    x0, y0, x1, y1 = guide_box(W, H)
    gw, gh = x1 - x0, y1 - y0
    P = lambda i: (lm[i].x * W, lm[i].y * H)
    pts = {i: P(i) for i in need}
    mx, my = gw * 0.04, gh * 0.04
    outside = [i for i, (x, y) in pts.items() if not (x0 + mx <= x <= x1 - mx and y0 + my <= y <= y1 - my)]
    if outside or pts[0][1] < y0 + gh * 0.07:
        issues.append("Guide box ke andar aao (sir se hips tak poora box mein)")

    sl, sr, hl, hr = pts[11], pts[12], pts[23], pts[24]
    smid = ((sl[0] + sr[0]) / 2, (sl[1] + sr[1]) / 2)
    hmid = ((hl[0] + hr[0]) / 2, (hl[1] + hr[1]) / 2)
    torso = abs(hmid[1] - smid[1])
    frac = torso / gh
    if frac < 0.18:
        issues.append("Thoda paas aao")
    elif frac > 0.46:
        issues.append("Thoda peeche jao")

    sw = abs(sl[0] - sr[0])
    if (sw / torso if torso > 0 else 0) < 0.5:
        issues.append("Seedha camera ki taraf rukh karo (side/tirchha mat khade ho)")
    ang = abs(math.degrees(math.atan2(sr[1] - sl[1], sr[0] - sl[0])))
    if min(ang, 180 - ang) > 8:
        issues.append("Kandhe seedhe rakho (jhuko mat)")

    xs = sorted([sl[0], sr[0]])
    for wi in (15, 16):
        if vis(lm[wi]) >= MIN_VIS:
            wx, wy = P(wi)
            if xs[0] + sw * 0.1 < wx < xs[1] - sw * 0.1 and smid[1] < wy < hmid[1]:
                issues.append("Haath kamar/pet ke saamne se hatao (body se thoda door neeche rakho)")
                break
    return issues


def sharpness(frame, box):
    x0, y0, x1, y1 = box
    g = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    s = 640 / max(g.shape)
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def open_camera(index, prefer=((1920, 1080), (1280, 720))):
    backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]
    for b in backends:
        cap = cv2.VideoCapture(index, b)
        if cap.isOpened():
            for w, h in prefer:        # sabse bara resolution jo camera de sake
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, w); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
                if int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) >= w - 8:
                    break
            return cap
        cap.release()
    return None


def _text(img, s, org, color=(255, 255, 255), scale=0.6, th=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), th + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, th, cv2.LINE_AA)


def _hud(img, lm, issues, good, remaining, auto):
    H, W = img.shape[:2]
    x0, y0, x1, y1 = guide_box(W, H)
    col = (80, 220, 80) if good else (60, 60, 255)
    cv2.rectangle(img, (x0, y0), (x1, y1), col, 3)
    if lm is not None:
        px = lambda i: (int(lm[i].x * W), int(lm[i].y * H))
        for a, b in ((11, 12), (11, 23), (12, 24), (23, 24)):
            if vis(lm[a]) > MIN_VIS and vis(lm[b]) > MIN_VIS:
                cv2.line(img, px(a), px(b), (120, 255, 0), 2)
        for i in (0, 11, 12, 23, 24):
            if vis(lm[i]) > MIN_VIS:
                cv2.circle(img, px(i), 6, (40, 40, 255), -1)
    if good:
        _text(img, "PERFECT - ruko, photo aa rahi hai" if auto else "PERFECT - SPACE dabao", (14, 32), (80, 255, 80), 0.8, 2)
    else:
        for k, s in enumerate(issues[:4]):
            _text(img, "! " + s, (14, 32 + 30 * k), (60, 60, 255), 0.7, 2)
    if remaining is not None:
        _text(img, str(max(1, math.ceil(remaining))), (W // 2 - 30, H // 2 + 40), (255, 255, 255), 4, 6)
    _text(img, f"SPACE: abhi photo | A: auto {'ON' if auto else 'OFF'} | Q: band", (14, H - 14), scale=0.55)


def run_capture(camera=0, model="full", out_dir=None, log=print):
    """Guided capture. Saved photo ka Path return karta hai, cancel par None."""
    out_dir = out_dir or (OUTPUT_DIR / "captures")
    out_dir.mkdir(parents=True, exist_ok=True)
    landmarker = create_landmarker(model, video=True, log=log)
    cap = open_camera(camera)
    if cap is None:
        raise RuntimeError("Camera nahi khula. Camera kisi aur app (Zoom/Teams) mein to nahi chal raha? Camera number badal ke dekho.")
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    log("Camera chalu. Guide box ke andar khade ho, haath body se door rakho. SPACE = abhi photo, Q = band.")

    auto, ok_since, bad_since, cd_end, forced, last_ts = True, None, None, None, False, -1
    result = None
    try:
        while True:
            ok, raw = cap.read()
            if not ok:
                raise RuntimeError("Camera se frame nahi aa raha.")
            H, W = raw.shape[:2]
            preview = cv2.flip(raw, 1)                      # sirf dikhane ke liye mirror; save asli (unflipped) hogi
            small = cv2.resize(preview, (640, max(1, int(640 * H / W))))
            ts = max(int(time.monotonic() * 1000), last_ts + 1); last_ts = ts
            res = landmarker.detect_for_video(to_mp_image(cv2.cvtColor(small, cv2.COLOR_BGR2RGB)), ts)
            lm = res.pose_landmarks[0] if res.pose_landmarks else None

            gx0, gy0, gx1, gy1 = guide_box(small.shape[1], small.shape[0])
            brightness = float(cv2.cvtColor(small[gy0:gy1, gx0:gx1], cv2.COLOR_BGR2GRAY).mean())
            issues = evaluate(lm, W, H, brightness)
            good, now = not issues, time.time()

            if cd_end is None:
                if good:
                    ok_since = ok_since or now
                    if auto and now - ok_since >= HOLD_OK:
                        cd_end, forced = now + COUNTDOWN, False
                else:
                    ok_since = None
            elif not forced:
                if good:
                    bad_since = None
                else:
                    bad_since = bad_since or now
                    if now - bad_since > 1.0:               # hil gaye/position bigdi -> countdown cancel
                        cd_end = ok_since = bad_since = None

            if cd_end is not None and now >= cd_end:
                box = guide_box(W, H)
                frames = [raw]
                for _ in range(BURST - 1):
                    time.sleep(0.04)
                    ok2, f = cap.read()
                    if ok2:
                        frames.append(f)
                best = max(frames, key=lambda f: sharpness(f, box))
                review = best.copy()
                s = min(1.0, 900 / max(review.shape[:2]))
                if s < 1: review = cv2.resize(review, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                _text(review, "ENTER: yeh photo use karo | R: dobara | Q: band", (14, 32), (80, 255, 80), 0.8, 2)
                cv2.imshow(WIN, review)
                k = cv2.waitKey(0) & 0xFF
                if k in (13, 10, ord("y")):
                    path = out_dir / datetime.now().strftime("capture_%Y%m%d_%H%M%S.jpg")
                    cv2.imwrite(str(path), best, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    result = path
                    break
                if k in (27, ord("q")):
                    break
                cd_end = ok_since = bad_since = None        # retake
                continue

            _hud(preview, lm, issues, good, (cd_end - now) if cd_end else None, auto)
            cv2.imshow(WIN, preview)
            k = cv2.waitKey(1) & 0xFF
            if k in (27, ord("q")) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                break
            elif k == ord(" "):
                cd_end, forced = now + COUNTDOWN, True
            elif k == ord("a"):
                auto = not auto; ok_since = None
    finally:
        cap.release(); cv2.destroyAllWindows(); landmarker.close()
    return result
