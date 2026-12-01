@echo off
setlocal
cd /d "%~dp0"
echo WARNING: Stop IIMT with Ctrl+C before restoring.
echo A copy of the current database is saved first.
set /p BACKUPPATH=Full path to .sqlite3 backup file: 
".venv\Scripts\python.exe" restore_backup.py "%BACKUPPATH%"
pause
