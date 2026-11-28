@echo off
cd /d "%~dp0"
call scripts\sync-catalog.bat
echo Starting MyStore (5500) and the shopping assistant Sam (8001)...
start "MyStore - port 5500" cmd /k "cd /d store && START-WEBSITE.bat"
start "Sam assistant - port 8001" cmd /k "cd /d shopping-assistant\server && run.bat"
if exist virtual-try-on\start.bat (
  start "Virtual try-on - port 8000" cmd /k "cd /d virtual-try-on && start.bat"
) else (
  echo.
  echo [!] virtual-try-on\start.bat not found. Start the try-on service on port 8000 yourself - see docs\SETUP.md section 5.
)
