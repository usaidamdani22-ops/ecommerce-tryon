import asyncio
import base64
import json
import io
import os
import tempfile
import time
import uuid
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

from tryon_core.env import load_env
load_env()

from tryon_core.config import OUTPUT_DIR
from tryon_core.photo_pipeline import run_photo_tryon

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MAX_LIVE_SECONDS = int(os.getenv("TRYON_MAX_LIVE_SECONDS", "60"))
MAX_LIVE_SESSIONS = int(os.getenv("TRYON_MAX_LIVE_SESSIONS", "1"))   # protects your paid Decart credits
KEEP_RESULTS_HOURS = int(os.getenv("TRYON_KEEP_RESULTS_HOURS", "24"))
_live_active = 0
app = FastAPI(title="Virtual Try-On API", version="1.1.0")
app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


@app.get("/")
def home():
    return FileResponse(WEB_DIR / "index.html")

@app.get("/widget.js")
def widget_js():
    return FileResponse(
        WEB_DIR / "widget.js",
        media_type="application/javascript"
    )

@app.get("/api/health")
def health():
    return {"ok": True, "service": "virtual-tryon", "live_limit_seconds": MAX_LIVE_SECONDS,
            "live_ready": bool(os.getenv("DECART_API_KEY", "").strip()), "model": "IDM-VTON"}


async def save_upload(upload: UploadFile, suffix=".jpg"):
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(400, "Empty image upload.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image must be 12 MB or smaller.")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
    except Exception:
        raise HTTPException(400, "Please upload a valid image file.")
    p = OUTPUT_DIR / "web_uploads"
    p.mkdir(parents=True, exist_ok=True)
    path = p / f"{uuid.uuid4().hex}{suffix}"
    path.write_bytes(data)
    return path


def cleanup_old_results():
    """Delete generated photos older than KEEP_RESULTS_HOURS (privacy: customer photos are not kept)."""
    cutoff = time.time() - KEEP_RESULTS_HOURS * 3600
    for d in OUTPUT_DIR.glob("photo_*"):
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                for f in d.iterdir():
                    f.unlink(missing_ok=True)
                d.rmdir()
        except Exception:
            pass


@app.post("/api/photo-tryon")
async def photo_tryon(person: UploadFile = File(...), garment: UploadFile = File(...),
                      use_cutout: bool = Form(True)):
    cleanup_old_results()
    person_path = await save_upload(person)
    try:
        garment_path = await save_upload(garment)
    except Exception:
        person_path.unlink(missing_ok=True)
        raise
    providers = ("IDM-VTON",)
    try:
        result = await asyncio.to_thread(
            run_photo_tryon, str(person_path), str(garment_path),
            use_cutout=use_cutout, providers=providers, log=lambda _: None
        )
        if not result or not result.get("results"):
            raise HTTPException(502, "AI try-on providers did not return a result. Try again later.")
        urls = {}
        for name, image in result["results"].items():
            out = Path(result["out_dir"]) / f"web_{name.lower().replace('-', '_')}.jpg"
            image.save(out, quality=92)
            urls[name] = f"/api/result/{out.parent.name}/{out.name}"
        return {"ok": True, "results": urls, "provider_names": list(result["results"].keys())}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Try-on failed: {str(exc)[:300]}") from exc
    finally:
        for path in (person_path, garment_path):
            try: path.unlink(missing_ok=True)
            except Exception: pass


@app.get("/api/result/{folder}/{filename}")
def get_result(folder: str, filename: str):
    # Only serve images from generated photo output folders.
    if not folder.startswith("photo_") or "/" in filename or "\\" in filename:
        raise HTTPException(404, "Result not found.")
    path = OUTPUT_DIR / folder / filename
    if not path.is_file() or path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(404, "Result not found.")
    return FileResponse(path)


@app.websocket("/api/live")
async def live_tryon(websocket: WebSocket):
    global _live_active
    await websocket.accept()
    session = None
    counted = False
    try:
        if _live_active >= MAX_LIVE_SESSIONS:
            await websocket.send_json({"type": "error", "message": "Another live session is running. Please try again in a minute."})
            return
        _live_active += 1
        counted = True
        # First client message is JSON: {type:"start", garment:"data:image/...;base64,...", prompt:"..."}
        first = await asyncio.wait_for(websocket.receive_text(), timeout=20)
        payload = json.loads(first)
        if payload.get("type") != "start" or not payload.get("garment"):
            await websocket.send_json({"type": "error", "message": "Send a garment image first."})
            return
        key = os.getenv("DECART_API_KEY", "").strip()
        if not key:
            await websocket.send_json({"type": "error", "message": "Live try-on is not configured: DECART_API_KEY is missing on the server (see docs/DECART.md)."})
            return
        try:
            image_bytes = base64.b64decode(payload["garment"].split(",", 1)[-1], validate=True)
        except Exception:
            await websocket.send_json({"type": "error", "message": "Garment image could not be read."})
            return
        if len(image_bytes) > MAX_UPLOAD_BYTES:
            await websocket.send_json({"type": "error", "message": "Garment image must be 12 MB or smaller."})
            return
        await websocket.send_json({"type": "status", "message": "Preparing the garment (background removal)..."})
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as temp:
            temp.write(image_bytes)
            shirt_path = temp.name
        try:
            from tryon_core.garment import prepare_reference_png
            ref = await asyncio.to_thread(prepare_reference_png, shirt_path, True, lambda _: None)
        finally:
            Path(shirt_path).unlink(missing_ok=True)

        from tryon_core.decart_live import DecartSession
        session = DecartSession(key, ref, payload.get("prompt") or None)
        session.start()
        await websocket.send_json({"type": "status", "message": "Connecting to Decart. Live AI processing may incur API charges."})

        closed = asyncio.Event()

        async def reader():
            """Receives camera frames continuously (a separate task, so no frame or disconnect is ever lost)."""
            try:
                while True:
                    message = await websocket.receive()
                    if message.get("type") == "websocket.disconnect":
                        break
                    data = message.get("bytes")
                    if data:
                        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                        if frame is not None:
                            session.push_frame(frame)
                    elif message.get("text") and '"stop"' in message["text"]:
                        break
            except Exception:
                pass
            finally:
                closed.set()

        reader_task = asyncio.create_task(reader())
        deadline = time.monotonic() + MAX_LIVE_SECONDS
        last_count = -1
        try:
            while not closed.is_set() and time.monotonic() < deadline:
                if session.error:
                    await websocket.send_json({"type": "error", "message": session.error[:300]})
                    break
                if session.latest_out is not None and session.out_count != last_count:
                    ok, encoded = cv2.imencode(".jpg", session.latest_out, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                    if ok:
                        await websocket.send_bytes(encoded.tobytes())
                        last_count = session.out_count
                await asyncio.sleep(0.02)
            if not closed.is_set() and time.monotonic() >= deadline:
                await websocket.send_json({"type": "status", "message": "Live session time limit reached."})
        finally:
            reader_task.cancel()
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc)[:300]})
        except Exception:
            pass
    finally:
        if counted:
            _live_active -= 1
        if session is not None:
            await asyncio.to_thread(session.stop)
        try:
            await websocket.close()
        except Exception:
            pass
