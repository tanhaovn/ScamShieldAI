@echo off
setlocal
title Scam Detector - Cloudflare Online
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Du an chua duoc cai dat moi truong Python.
    echo Hay nhap dup SETUP_PROJECT.bat truoc.
    pause
    exit /b 1
)

echo Dang khoi dong he thong va tao link Online...
echo Chi mo link HTTPS Cloudflare. Neu bi gioi han 429, he thong se cho va tu thu lai.
echo Che do nay chay AI tren may nay; Cloudflare chi tao link truy cap tu Internet.
echo Day khong phai trien khai backend len may chu cloud. Can giu may va cua so nay mo.
".venv\Scripts\python.exe" -u scripts\run_online.py %*
set "ONLINE_EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%ONLINE_EXIT_CODE%"=="0" (
    echo [LOI] Khong the duy tri che do online. Xem thong bao o tren.
    echo Log chi tiet: runtime\online-backend.log va runtime\online-cloudflared.log
) else (
    echo He thong da dung.
)
pause
exit /b %ONLINE_EXIT_CODE%
