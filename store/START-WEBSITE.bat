@echo off
cd /d "%~dp0"
REM MyStore website + Sam backend on http://localhost:5500
set PYTHONHOME=
py -3 -c "import sklearn" >nul 2>&1
if errorlevel 1 (
  echo Installing Python ML dependency for recommendations...
  py -3 -m pip install -r requirements.txt
  if errorlevel 1 python -m pip install -r requirements.txt
)
start "" http://localhost:5500
py -3 assistant\server.py
if errorlevel 1 python assistant\server.py
pause
