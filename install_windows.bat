@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if %errorlevel% equ 0 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if errorlevel 1 (
    echo Python 3.11+ not found. Install Python from python.org and enable Add Python to PATH.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation failed. Check Python and internet access for first install.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "from app import app; print('Database ready:', app.config['DATABASE'])"
echo Installation complete. Run start.bat.
pause
