#!/usr/bin/env bash
# macOS / Linux launcher. Ctrl+C stops everything.
cd "$(dirname "$0")" || exit 1
bash scripts/sync-catalog.sh
python3 store/assistant/server.py & P1=$!
(cd shopping-assistant/server && ASSISTANT_ALLOWED_ORIGINS=http://localhost:5500 python3 server.py --port 8001) & P2=$!
P3=""
if [ -x virtual-try-on/start.sh ]; then (cd virtual-try-on && ./start.sh) & P3=$!; else echo "[!] virtual-try-on/start.sh not found - start the try-on service on port 8000 yourself (docs/SETUP.md section 5)"; fi
trap 'kill $P1 $P2 $P3 2>/dev/null' INT TERM
echo "Open http://localhost:5500"; wait
