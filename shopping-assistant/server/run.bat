@echo off
cd /d "%~dp0"
set ASSISTANT_ALLOWED_ORIGINS=http://localhost:5500
py -3 server.py --port 8001
pause
