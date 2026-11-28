"""Live AI try-on (Decart Lucy VTON) - camera + movement ke saath real-time fit.

  set DECART_API_KEY=dct_xxx
  python live_decart.py --shirt shirt.jpg [--prompt "navy hoodie with white logo"] [--max-seconds 120]

Keys:  S = snapshot | M = mirror on/off | P = chhota camera preview on/off | Q / Esc = band
Dhyan: har second par paise (ya free credits) katte hain - isliye session ki time limit hoti hai.
"""
import argparse, os, sys, time
from datetime import datetime
import cv2

from tryon_core.config import OUTPUT_DIR
from tryon_core.capture import open_camera
from tryon_core.garment import prepare_reference_png
from tryon_core.decart_live import DecartSession, PRICE_PER_SEC

WIN = "Live AI Try-On (Decart)"


def put_text(img, s, org, color=(255, 255, 255), scale=0.6, th=1):
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), th + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, th, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser(description="Live AI Virtual Try-On (Decart)")
    ap.add_argument("--shirt", required=True, help="shirt ki photo")
    ap.add_argument("--prompt", default="", help="shirt ka description (optional, English mein behtar), jaise 'navy blue hoodie with white logo'")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--max-seconds", type=int, default=120, help="itne second baad session khud band (paise bachane ke liye)")
    ap.add_argument("--no-cutout", action="store_true", help="shirt ka background na hatao")
    ap.add_argument("--fast", action="store_true", help="fast mode (kam delay, lekin 2x paise)")
    ap.add_argument("--api-key", default=None, help="ya DECART_API_KEY environment variable")
    a = ap.parse_args()

    key = (a.api_key or os.environ.get("DECART_API_KEY", "")).strip()
    if not key:
        sys.exit("ERROR: Decart API key nahi mili. GUI mein daalo ya 'set DECART_API_KEY=dct_...' chalao.")
    try:
        import decart, livekit  # noqa: F401
    except ImportError:
        sys.exit("ERROR: decart install nahi hai. Chalao:  pip install \"decart[realtime]\"")

    prompt = ""
    if a.prompt.strip():
        prompt = f"Substitute the current top with {a.prompt.strip()}, matching the reference image exactly"
    ref = prepare_reference_png(a.shirt, use_cutout=not a.no_cutout, log=lambda m: print(m, flush=True))

    cap = open_camera(a.camera, prefer=((1280, 720),))
    if cap is None:
        sys.exit("ERROR: Camera nahi khula. Zoom/Teams band karo ya camera number badlo.")

    sess = DecartSession(key, ref, prompt or None, speed="fast" if a.fast else None)
    print("Decart se connect ho raha hoon... (paise/credits ab se katna shuru)", flush=True)
    sess.start()
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)

    rate = PRICE_PER_SEC * (2 if a.fast else 1)
    mirror, pip = True, True
    t0, shown_err, fps, fps_n, fps_t, last_cnt = time.time(), False, 0.0, 0, time.time(), 0
    snap_dir = OUTPUT_DIR / "snapshots"; snap_dir.mkdir(parents=True, exist_ok=True)
    reason = "band kiya"
    try:
        while True:
            ok, raw = cap.read()
            if not ok:
                reason = "camera se frame nahi aa raha"; break
            sess.push_frame(raw)
            out = sess.latest_out
            elapsed = time.time() - t0

            disp = out if out is not None else raw
            disp = disp.copy()
            if mirror:
                disp = cv2.flip(disp, 1)
            H, W = disp.shape[:2]
            if out is not None and pip:                       # chhota asli camera preview
                small = cv2.resize(cv2.flip(raw, 1) if mirror else raw, (W // 5, int(H / 5)))
                disp[H - small.shape[0] - 10:H - 10, W - small.shape[1] - 10:W - 10] = small

            if sess.out_count != last_cnt:
                fps_n += sess.out_count - last_cnt; last_cnt = sess.out_count
            if time.time() - fps_t >= 1:
                fps, fps_n, fps_t = fps_n / (time.time() - fps_t), 0, time.time()

            status = "AI chal raha hai" if out is not None else "Connect ho raha hai... (pehli frame mein kuch second lagte hain)"
            put_text(disp, f"{status} | {fps:.0f} FPS | {int(elapsed)}s / {a.max_seconds}s | ~${elapsed * rate:.2f}",
                     (12, 28), (80, 255, 80) if out is not None else (60, 200, 255))
            if sess.error:
                put_text(disp, "ERROR: " + sess.error[:90], (12, 58), (60, 60, 255))
                if not shown_err:
                    print("ERROR:", sess.error, flush=True); shown_err = True
            put_text(disp, "S: snapshot | M: mirror | P: preview | Q: band", (12, H - 14), scale=0.5)
            cv2.imshow(WIN, disp)

            k = cv2.waitKey(1) & 0xFF
            if k in (27, ord("q")) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                break
            elif k == ord("s") and out is not None:
                p = snap_dir / datetime.now().strftime("live_%Y%m%d_%H%M%S.png")
                cv2.imwrite(str(p), out); print("Snapshot saved:", p, flush=True)
            elif k == ord("m"):
                mirror = not mirror
            elif k == ord("p"):
                pip = not pip
            if elapsed >= a.max_seconds:
                reason = f"{a.max_seconds}s ki limit puri hui"; break
            if sess.finished and out is None and sess.error:
                time.sleep(3); reason = "connect nahi hua"; break
    finally:
        print(f"Session band: {reason}. Lagbhag {time.time() - t0:.0f}s, ~${(time.time() - t0) * rate:.2f}", flush=True)
        sess.stop(); cap.release(); cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
