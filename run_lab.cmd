@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup_lab.cmd first.
  exit /b 1
)
echo Open the loopback URL shown below. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m mac_sim --serve-web %*
exit /b %errorlevel%
