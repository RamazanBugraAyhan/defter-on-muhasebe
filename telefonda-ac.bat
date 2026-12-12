@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=venv\Scripts\python.exe"

if not exist "%PY%" (
  echo Sanal ortam kuruluyor, ilk seferde biraz surebilir...
  python -m venv venv || py -m venv venv
)
if not exist "%PY%" (
  echo Python bulunamadi. python.org adresinden Python 3 kurun ve "Add to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)

"%PY%" -c "import django, argon2, cryptography" >nul 2>&1
if errorlevel 1 (
  echo Gerekli paketler yukleniyor...
  "%PY%" -m pip install --upgrade pip >nul
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Paketler yuklenemedi. Internet baglantinizi kontrol edin.
    pause
    exit /b 1
  )
)

if not exist ".env" copy ".env.example" ".env" >nul

"%PY%" manage.py migrate
"%PY%" manage.py telefon
pause
