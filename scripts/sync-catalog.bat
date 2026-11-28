@echo off
REM Sam (shopping-assistant) reads its own copy of the catalogue. Run after editing store\js\config.js or synonyms.js.
cd /d "%~dp0.."
copy /Y store\js\config.js shopping-assistant\js\config.js >nul
copy /Y store\js\synonyms.js shopping-assistant\js\synonyms.js >nul
echo Catalogue synced: store to shopping-assistant
