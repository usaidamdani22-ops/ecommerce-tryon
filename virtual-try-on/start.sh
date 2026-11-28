#!/usr/bin/env bash
# Starts the virtual try-on service on http://localhost:8000 (first run creates .venv and installs packages)
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  PY=$(command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)
  "$PY" -m venv .venv && .venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements-web.txt || exit 1
fi
if [ -f .env ]; then set -a; . ./.env; set +a; fi
[ -z "$DECART_API_KEY" ] && echo "[i] DECART_API_KEY not set - Upload Photo mode works, Live mode will not."
exec .venv/bin/python -m uvicorn web_server:app --host 127.0.0.1 --port 8000
