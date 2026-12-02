@echo off
title Hand Tracker System
cd /d "%~dp0"

echo ========================================================
echo          Starting Hand Tracker Python System...
echo ========================================================

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py
) else (
    python run.py
)

pause
