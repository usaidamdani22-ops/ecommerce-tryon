# Virtual try-on service (port 8000)

FastAPI service that powers the **✨ Try on** button of the store.

- Start: `start.bat` (Windows) or `./start.sh` (macOS/Linux). The first run creates `.venv` and installs `requirements-web.txt`
- Health check: http://localhost:8000/api/health
- Widget loaded by the store: http://localhost:8000/widget.js
- Keys: copy `.env.example` to `.env` (never commit it)
- Full integration notes: [../docs/SETUP.md](../docs/SETUP.md) section 5 · original project notes: `README_ORIGINAL.md`, `README_WEB.md`

Routes: `GET /api/health`, `POST /api/photo-tryon`, `WS /api/live`, `GET /widget.js`, `GET /` (UI; `?embed=1` for the store overlay).
Uploaded photos/results go to `outputs/` (git-ignored, private). Models download on first run (git-ignored).
