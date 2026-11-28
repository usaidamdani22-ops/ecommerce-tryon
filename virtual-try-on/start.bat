@echo off
REM Starts the virtual try-on service on http://localhost:8000 (first run creates .venv and installs packages - takes a few minutes)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Creating virtual environment...
  py -3.12 -m venv .venv 2>nul || py -3.11 -m venv .venv 2>nul || py -3.10 -m venv .venv 2>nul || py -3 -m venv .venv
  if not exist .venv\Scripts\python.exe ( echo ERROR: Python 3.10-3.12 not found. Install it from python.org & pause & exit /b 1 )
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements-web.txt || ( echo ERROR: package install failed & pause & exit /b 1 )
)
if exist .env for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do if not "%%b"=="" set "%%a=%%b"
if "%DECART_API_KEY%"=="" echo [i] DECART_API_KEY not set - Upload Photo mode works, Live mode will not.
.venv\Scripts\python -m uvicorn web_server:app --host 127.0.0.1 --port 8000
pause
