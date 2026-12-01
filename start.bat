@echo off
setlocal
set "IIMT_ACCESS_MODE=lan"
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment not found. Run install_windows.bat first.
  pause
  exit /b 1
)
echo Starting IIMT on port 8000. Keep this window open.
echo On this PC: http://127.0.0.1:8000
 echo On office PCs: http://YOUR-HOST-LAN-IP:8000
".venv\Scripts\waitress-serve.exe" --listen=0.0.0.0:8000 --threads=6 app:app
pause
