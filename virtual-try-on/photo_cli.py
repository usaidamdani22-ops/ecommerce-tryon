"""Command line se try-on.
  python photo_cli.py --person me.jpg --shirt shirt.jpg
  python photo_cli.py --capture --shirt shirt.jpg        (pehle camera se photo, phir try-on)
"""
import argparse, sys

ap = argparse.ArgumentParser(description="AI Virtual Try-On")
ap.add_argument("--person", help="person ki photo (ya --capture use karo)")
ap.add_argument("--capture", action="store_true", help="camera se guided photo lo")
ap.add_argument("--camera", type=int, default=0)
ap.add_argument("--shirt", required=True, help="shirt ki photo")
ap.add_argument("--no-cutout", action="store_true", help="shirt ka background na hatao")
ap.add_argument("--token", default=None, help="optional Hugging Face token (ya HF_TOKEN env variable)")
ap.add_argument("--gemini", action="store_true", help="HF skip: sirf Gemini ke liye photos + prompt taiyar karo")
ap.add_argument("--yes", action="store_true", help="photo quality issues hon tab bhi bina puche chalao")
a = ap.parse_args()

from tryon_core.photo_pipeline import run_photo_tryon, PROVIDERS

person = a.person
if a.capture:
    from tryon_core.capture import run_capture
    p = run_capture(a.camera, log=print)
    if p is None:
        sys.exit("Capture cancel ho gaya.")
    person = str(p)
if not person:
    sys.exit("--person ya --capture dena zaroori hai")

def confirm(issues):
    print("Photo mein problems:", "; ".join(issues))
    return a.yes or input("Phir bhi continue karein? (y/n): ").strip().lower().startswith("y")

res = run_photo_tryon(person, a.shirt, use_cutout=not a.no_cutout, hf_token=a.token, confirm=confirm,
                      providers=() if a.gemini else tuple(PROVIDERS))
if res: print("Demo board:", res["board"])
