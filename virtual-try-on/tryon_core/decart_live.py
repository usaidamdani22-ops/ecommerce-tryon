"""Live real-time AI try-on (Decart Lucy VTON). Camera frames Decart ke cloud GPU par jaate hain aur
kapde ke saath edited video wapas aati hai - movement ke saath fit hota rehta hai. GPU local nahi chahiye.

Paid per second ($0.02/sec standard, fast mode 2x). Isliye session ki max time limit hoti hai.
"""
import asyncio, threading, time
import numpy as np
import cv2

DEFAULT_MODEL = "lucy-vton-latest"
DEFAULT_BASE_URL = "wss://api3.decart.ai"
DEFAULT_PROMPT = ("Substitute the current top with the garment from the reference image, "
                  "matching its exact color, pattern, logo, material and fit")
PRICE_PER_SEC = 0.02


def fit_cover(frame, W, H):
    """Frame ko W x H (16:9) mein center-crop + resize karo (stretch nahi hota)."""
    h, w = frame.shape[:2]
    s = max(W / w, H / h)
    nw, nh = int(round(w * s)), int(round(h * s))
    r = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    x0, y0 = (nw - W) // 2, (nh - H) // 2
    return r[y0:y0 + H, x0:x0 + W]


class DecartSession:
    def __init__(self, api_key, ref_image_bytes, prompt=None, model=DEFAULT_MODEL, speed=None,
                 base_url=DEFAULT_BASE_URL):
        self.api_key, self.ref, self.model_name, self.speed, self.base_url = api_key, ref_image_bytes, model, speed, base_url
        self.prompt = (prompt or "").strip() or DEFAULT_PROMPT
        self.latest_in = None          # sabse nayi camera frame (BGR, model size)
        self.latest_out = None         # sabse nayi AI frame (BGR)
        self.out_count = 0
        self.state = "connecting"
        self.error = None
        self.width = self.height = None
        self._stop = threading.Event()
        self._thread = None

    # ---- main thread API
    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def push_frame(self, bgr):
        if self.width:
            self.latest_in = fit_cover(bgr, self.width, self.height)

    def stop(self, timeout=8):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)

    @property
    def finished(self):
        return self._thread is not None and not self._thread.is_alive()

    # ---- background thread (asyncio)
    def _run(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main(loop))
        except Exception as e:                       # connect fail, invalid key, no credits, etc.
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.state = "disconnected"
            loop.close()

    async def _main(self, loop):
        from livekit import rtc
        from decart import models
        from decart.realtime import RealtimeClient, RealtimeConnectOptions
        from decart.types import ModelState, Prompt

        model = models.realtime(self.model_name)
        self.width, self.height = model.width, model.height
        source = rtc.VideoSource(model.width, model.height)
        track = rtc.LocalVideoTrack.create_video_track("camera", source)
        consumers = []

        async def consume(remote_track):
            stream = rtc.VideoStream(remote_track, format=rtc.VideoBufferType.BGRA)
            async for ev in stream:
                f = ev.frame
                if f.type != rtc.VideoBufferType.BGRA:
                    f = f.convert(rtc.VideoBufferType.BGRA)
                arr = np.frombuffer(f.data, np.uint8).reshape(f.height, f.width, 4)
                self.latest_out = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
                self.out_count += 1
                if self._stop.is_set():
                    break

        def on_remote(remote_track):
            loop.call_soon_threadsafe(lambda: consumers.append(asyncio.ensure_future(consume(remote_track))))

        options = RealtimeConnectOptions(
            model=model, on_remote_stream=on_remote, speed=self.speed,
            initial_state=ModelState(prompt=Prompt(text=self.prompt, enhance=False), image=self.ref))
        client = await RealtimeClient.connect(base_url=self.base_url, api_key=self.api_key,
                                              local_track=track, options=options)
        client.on("connection_change", lambda s: setattr(self, "state", s))
        client.on("error", lambda e: setattr(self, "error", str(e)))
        self.state = "connected"
        try:
            last = None
            while not self._stop.is_set():
                f = self.latest_in
                if f is not None and f is not last:
                    last = f
                    bgra = cv2.cvtColor(f, cv2.COLOR_BGR2BGRA)
                    source.capture_frame(rtc.VideoFrame(model.width, model.height, rtc.VideoBufferType.BGRA,
                                                        bgra.tobytes()),
                                         timestamp_us=int(time.monotonic() * 1e6))
                await asyncio.sleep(1.0 / max(1, model.fps))
        finally:
            for c in consumers:
                c.cancel()
            await client.disconnect()
