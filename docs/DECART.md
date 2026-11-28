# Decart API key: how to add it (live try-on)

Only **Live try-on** needs a Decart key. **Upload photo** mode works without it. The key is secret and paid, so it lives **only on the server** (the Python try-on service on port 8000), never in the website code.

## 1. Get the key
1. Create an account on **https://decart.ai** and open the developer/API section of your dashboard.
2. Create an API key and copy it. Add credit/billing if your account requires it. Live mode is billed per second of video (the code assumes about $0.02/sec; check decart.ai for current prices).

## 2. Add it on your own computer (local demo)
1. Open the folder `virtual-try-on/`.
2. Copy `.env.example` to a new file named **`.env`** (same folder).
3. Edit `.env` and paste the key after the equals sign, no quotes, no spaces:
   ```
   DECART_API_KEY=your_key_here
   HF_TOKEN=
   TRYON_MAX_LIVE_SECONDS=60
   ```
4. Restart the try-on service (close its window and run `start-all.bat` again, or `virtual-try-on\start.bat`).
5. Check: open http://localhost:8000/api/health. It must show `"live_ready": true`.
6. In the shop press **Try on** on any clothing item, open the **Live try-on** tab, press **Start**, allow the camera.

`.env` is already in `.gitignore`, so it never goes to GitHub. **Never** paste the key into any `.js`/`.html` file or into GitHub.

## 3. Add it on a live server (production)
Do not upload `.env`. Set an **environment variable** in your hosting dashboard (Render, Railway, Fly.io, a VPS, etc.):

| Name | Value |
|---|---|
| `DECART_API_KEY` | your key |
| `TRYON_MAX_LIVE_SECONDS` | `60` (limits cost per session) |
| `TRYON_MAX_LIVE_SESSIONS` | `1` (how many people can use live mode at once) |

Start command: `uvicorn web_server:app --host 0.0.0.0 --port $PORT` (install `requirements-web.txt` first).
Then:
1. Host the try-on service on **HTTPS** (browsers only allow the camera on HTTPS or localhost).
2. In `store/js/config.js` change `SERVICES.tryon` (and `SERVICES.assistant`) from `http://localhost:...` to your live HTTPS addresses.
3. On the assistant server set `ASSISTANT_ALLOWED_ORIGINS=https://your-store-domain`.

## 4. Troubleshooting
| Message | Fix |
|---|---|
| "Live mode is not set up yet" | `.env` missing or key empty; restart the service; check `/api/health` |
| "Another live session is running" | Only 1 session at a time; wait or raise `TRYON_MAX_LIVE_SESSIONS` |
| Error right after connecting | Key invalid or no credit left on your Decart account |
| Camera does not start | Allow camera in the browser; use `http://localhost` or HTTPS |
