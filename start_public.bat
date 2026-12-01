@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\waitress-serve.exe" (
  echo Python environment not found. Run install_windows.bat first.
  pause
  exit /b 1
)
if "%IIMT_PUBLIC_HOSTNAME%"=="" (
  echo ERROR: Set your public hostname in the IIMT_PUBLIC_HOSTNAME environment variable.
  echo Example in this CMD window: set "IIMT_PUBLIC_HOSTNAME=inventory.example.com"
  pause
  exit /b 1
)
set "IIMT_ACCESS_MODE=tunnel"
echo Starting protected IIMT origin on localhost port 8000 ONLY.
echo Public URL: https://%IIMT_PUBLIC_HOSTNAME%
echo Start cloudflared separately. Do NOT forward port 8000 on the router.
".venv\Scripts\waitress-serve.exe" --listen=127.0.0.1:8000 --threads=6 app:app
pause
