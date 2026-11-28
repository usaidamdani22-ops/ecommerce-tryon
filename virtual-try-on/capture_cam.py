"""Camera se guided photo capture:  python capture_cam.py   (GUI isko khud chalata hai)"""
import argparse, sys
from tryon_core.capture import run_capture

ap = argparse.ArgumentParser()
ap.add_argument("--camera", type=int, default=0, help="camera index (0 = default webcam)")
ap.add_argument("--model", default="full", choices=["lite", "full", "heavy"], help="guidance ke liye pose model")
a = ap.parse_args()

try:
    p = run_capture(a.camera, a.model, log=lambda m: print(m, flush=True))
except Exception as e:
    print("ERROR:", e, flush=True); sys.exit(2)
if p is None:
    print("Capture cancel ho gaya.", flush=True); sys.exit(1)
print("CAPTURED:" + str(p), flush=True)
