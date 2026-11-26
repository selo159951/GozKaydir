@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Once kurulum.bat calistirin.
    pause
    exit /b 1
)
rem Sorun ayiklamak icin: kayitlari konsolda da gosterir.
".venv\Scripts\python.exe" goz_kaydir.py %*
pause
