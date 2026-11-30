@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================================
echo   Stickman Shorts Studio v2.0 (100%% Free Drag-and-Drop)
echo ========================================================
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" server.py
) else (
    python server.py
)
pause
