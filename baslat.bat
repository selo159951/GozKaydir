@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Once kurulum.bat calistirin.
    pause
    exit /b 1
)
rem Konsol penceresi acmadan, sistem tepsisinde calisir.
start "" ".venv\Scripts\pythonw.exe" goz_kaydir.py %*
