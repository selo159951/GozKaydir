@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

if not exist "%PY%" (
    echo Python 3.12 kuruluyor...
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
)
if not exist "%PY%" (
    echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.12 kurun.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" "%PY%" -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Paket kurulumu basarisiz & pause & exit /b 1)

echo.
echo Kurulum tamam. Baslatmak icin baslat.bat dosyasini calistirin.
pause
