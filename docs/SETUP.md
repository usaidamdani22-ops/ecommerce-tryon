# Setup guide

## 1. What you need
- **Python 3.9+** (Windows: the `py` launcher; macOS/Linux: `python3`)
- **Git**
- **Chrome or Edge**, and a **webcam** if your try-on uses live camera
- Optional: **Node.js 18+** only to run the browser tests

## 2. Get the code
```bash
git clone <this-repo-url>
cd ecommerce-tryon
pip install -r store/requirements.txt
```
The try-on packages are installed automatically into `virtual-try-on/.venv` on first start (section 5).

## 3. Ports
| Port | Service | Folder |
|---|---|---|
| 5500 | Store + recommendations API | `store/` |
| 8001 | Sam assistant (API + widget) | `shopping-assistant/server/` |
| 8000 | Virtual try-on | `virtual-try-on/` |

Open the shop at **http://localhost:5500** exactly. Sam only accepts that origin (CORS).

## 4. Start everything
**Easiest:** `start-all.bat` (Windows) or `./start-all.sh` (macOS/Linux).

**Manual (three terminals):**
```bash
# Terminal 1 - store (Windows: py -3 ; set PYTHONHOME= if Python complains)
cd store
py -3 assistant\server.py

# Terminal 2 - Sam
cd shopping-assistant\server
run.bat            # macOS/Linux: ./run.sh

# Terminal 3 - virtual try-on (first run installs packages)
cd virtual-try-on
start.bat           # macOS/Linux: ./start.sh
```

## 5. Virtual try-on service (port 8000)
The service lives in `virtual-try-on/` (FastAPI). The shop is already wired to it.

**Start it:** `start-all` does it for you, or run `virtual-try-on\start.bat` (macOS/Linux: `./start.sh`).
The first run creates a `.venv` and installs the packages (a few minutes, large download); later runs start in seconds.
Python **3.10–3.12** is recommended (the launcher tries 3.12, 3.11, 3.10, then any Python 3).

**Two modes inside the try-on window**
- **Upload Photo:** the customer uploads their photo; the garment image comes from the product they clicked. Uses the free Hugging Face Space *IDM-VTON*, so speed and quota depend on those services.
- **Live Try-On:** webcam frames go through a WebSocket to Decart's real-time AI. Needs a **paid Decart API key** and is limited to 60 s per session by default.

**Keys (optional, kept out of Git):** copy `virtual-try-on/.env.example` to `.env` and fill in
`DECART_API_KEY` (live mode) and `HF_TOKEN` (more free photo-mode quota). `start.bat` / `start.sh` load that file. Without keys, Upload Photo mode still works within the free quota.

**First-run downloads (automatic):** the MediaPipe pose model (about 10 MB) and the background-removal model are downloaded on first use into `virtual-try-on/models/` and `virtual-try-on/data_cache/`. They are git-ignored, so they are not stored in the repo and no Git LFS is needed.

**How the shop connects** (already done in `store/index.html`):
```html
<script src="http://localhost:8000/widget.js"
        data-api="http://localhost:8000" data-color="#0e7490"
        onload="window.TRYON_STATUS='ready'"
        onerror="window.TRYON_STATUS='offline'"></script>
```
- A product shows **✨ Try on** when it has `tryon:true` in `store/js/config.js` (27 products: clothing and eyewear).
- The button carries `data-tryon-garment="images/<file>.jpg"` and optionally `data-tryon-gender="m|f"`. `widget.js` opens the try-on in a full-screen overlay (an iframe of `http://localhost:8000/?embed=1`), then sends it that product image.
- The browser camera works on `localhost` (development) or HTTPS (production).

**Limits to know about (from the original project notes):** IDM-VTON's licence may restrict commercial use, and a production deployment needs authentication, rate limiting, privacy/consent notices and clean-up of stored photos. Uploaded photos and results are saved under `virtual-try-on/outputs/`, which is git-ignored — never commit it.

## 5b. Check that it works
| Check | Expected |
|---|---|
| http://localhost:5500 | the shop loads |
| http://localhost:5500/api/recommendations?product_id=3&limit=4 | JSON with 4 similar products |
| http://localhost:8001/api/assistant/health | `{"ok": true, ...}` |
| http://localhost:8001/widget/assistant.js | JavaScript file |
| http://localhost:8000/widget.js | JavaScript file (try-on service) |
| Shop page → chat button bottom-right | Sam opens |
| A clothing product → **✨ Try on** | try-on window opens |

## 6. Using the features
- **Recommendations:** click a product; four similar products appear in its details.
- **Try-on:** press ✨ Try on on any clothing/eyewear card, or tell Sam "try on the Aviator Sunglasses".
- **Sam examples:** "show running shoes under 5000", "compare the smart watch and rose gold watch", "add it to my cart", "mujhe sasta joota dikhao", "contact number kya hai", "checkout".
  Cart clearing and sending the order always ask for your confirmation first.

## 7. Customise
- Products, prices, WhatsApp number, store details: `store/js/config.js`, then run `scripts/sync-catalog.bat` (or `.sh`).
- New try-on product: add `tryon:true` (and `gender:"m"` or `"f"`) to its line, plus its image in `store/images/`.
- Search words (e.g. "earphones", "shades"): `store/js/synonyms.js`.
- Optional cloud AI for Sam's wording: copy `shopping-assistant/server/.env.example` to `.env` and add a key. Without a key everything works with built-in rules.

## 8. Troubleshooting
| Problem | Fix |
|---|---|
| Chat button missing | Sam is not running on 8001, or the shop was opened as `127.0.0.1` / a file. Use http://localhost:5500 |
| Sam says try-on is offline | Start the try-on service on port 8000 (`virtual-try-on\start.bat`) and refresh |
| First try-on start is slow / looks stuck | It is installing packages and downloading models; wait for "Uvicorn running on http://127.0.0.1:8000" |
| Package install fails | Use Python 3.10–3.12, delete `virtual-try-on/.venv`, then start again |
| Photo try-on errors or is slow | Free Hugging Face quota used up or the Space is busy: set `HF_TOKEN` in `.env` or retry later |
| Live mode says "missing DECART_API_KEY" | Add the key to `virtual-try-on/.env` and restart the try-on |
| Camera does not start | Allow the camera for `localhost` in the browser and use `http://localhost` (not a file or IP address) |
| "Try on" opens nothing | Check browser console (F12) for CORS or 404 on `localhost:8000` |
| Recommendations show an error (503) | `pip install -r store/requirements.txt` |
| "Address already in use" | Another program uses 5500/8001/8000. Close it or stop the old server |
| Windows: Python launcher error | In PowerShell run `$env:PYTHONHOME=""` first (CMD: `set PYTHONHOME=`) |
| Sam shows old products or phone number | Run `scripts/sync-catalog` and restart Sam |

## 9. Tests (developers)
```bash
cd store
node --test                                   # store logic - passes
python -m unittest discover -s assistant/tests # see note below
cd tests && npm install && npm run e2e         # real-browser test (needs Chrome/Edge)
```
Note: the Python unit tests were written for the original 8-product catalogue and several now fail on the 48-product catalogue. They need updating; the app itself runs fine.

## 10. Publishing to GitHub
```bash
git init
git add .
git commit -m "MyStore with virtual try-on and shopping assistant"
git branch -M main
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```
No file in this repo is near GitHub's 100 MB limit: the try-on models are downloaded at first run, not stored in Git.
