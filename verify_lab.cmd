@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup first: py -3 -m venv .venv
  echo Then: .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m scripts.verify_release %*
set code=%errorlevel%
echo See output\verification\status.json
pause
exit /b %code%
