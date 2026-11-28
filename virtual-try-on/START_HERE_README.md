# Virtual Try-On Web Integration Prototype

This bundle adapts the existing Python Virtual Try-On project into a web prototype with two modes:
- **Upload Photo**: sends a person photo and product/garment image to the existing `run_photo_tryon()` pipeline.
- **Live Try-On**: browser camera frames are sent to a FastAPI WebSocket, then to the existing Decart real-time session.

## Important limitations

- This is an integration prototype, not a direct modification of Daraz. A marketplace must permit the integration or a browser extension/other approved approach must be used.
- The browser camera requires `localhost` for local development or HTTPS in production.
- Live mode needs a valid Decart API key and may incur charges. The default server-side live limit is 60 seconds (`TRYON_MAX_LIVE_SECONDS`).
- Photo mode relies on public Hugging Face Spaces (`IDM-VTON`) and their availability, quotas, and license terms. IDM-VTON may be restricted for commercial use; verify provider terms before company deployment.
- For production, add authentication, rate limiting, privacy/consent notices, storage cleanup, abuse prevention, logging, monitoring, and a cost/billing plan. Do not deploy an unrestricted public API.

## Setup on Windows

Use Python 3.10–3.12 (recommended by the original project). From the project directory:

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-web.txt
```

Set the Decart key in the same Command Prompt window (live mode only):

```bat
set DECART_API_KEY=dct_your_real_key_here
```

Do not put your real key in HTML, JavaScript, Git, or a public repository.

Start the web server:

```bat
python -m uvicorn web_server:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## API routes

- `GET /api/health` — service health.
- `POST /api/photo-tryon` — multipart form fields: `person`, `garment`, `provider` (optional, ignored: IDM-VTON only), `use_cutout`.
- `WS /api/live` — first send a JSON text message `{ "type":"start", "garment":"data:image/png;base64,...", "prompt":"optional garment description" }`; then send JPEG camera frames as binary messages. AI output frames are returned as JPEG binary messages.

## Store integration

For a store that controls its website, add an approved widget/iframe to the product page and pass the current product image to the try-on page. Example iframe:

```html
<iframe
  src="https://YOUR-TRYON-DOMAIN.example/?productImage=https%3A%2F%2FSTORE-CDN.example%2Fshirt.jpg"
  title="Virtual Try-On"
  style="width:100%;height:780px;border:0;border-radius:16px"
  allow="camera; fullscreen"
></iframe>
```

This sample is only a placement example: the current demo UI uses file uploads and does not yet auto-read `productImage`. Before production, add a validated product-image URL loader and restrict allowed domains to prevent abuse. Never assume a store permits arbitrary third-party scripts.

## Folder contents

- `web_server.py` — FastAPI API and WebSocket bridge.
- `web/index.html` — responsive demo interface.
- `tryon_core/` and existing Python files — original AI try-on implementation.
- `models/pose_landmarker_full.task` — included if present in the original archive.
- `requirements-web.txt` — web + AI dependencies.

## Troubleshooting

- `DECART_API_KEY` missing: set it in the server terminal and restart the server.
- Browser camera not allowed: use `localhost` or HTTPS and grant camera permission.
- Photo try-on fails: check internet access, Hugging Face availability/quotas, and Python package compatibility.
- First run can be slow because image segmentation/pose models may download.
- If package installation fails, use Python 3.10–3.12 and install into a fresh virtual environment rather than reusing the old `.venv`.
