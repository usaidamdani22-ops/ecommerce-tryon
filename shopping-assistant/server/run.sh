#!/usr/bin/env bash
cd "$(dirname "$0")"
export ASSISTANT_ALLOWED_ORIGINS="http://localhost:5500"
python3 server.py --port 8001
