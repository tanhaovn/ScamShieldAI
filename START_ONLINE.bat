@echo off
setlocal
title Scam Detector - Online Public Mode
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Du an chua duoc cai dat moi truong Python.
    echo Hay nhap dup SETUP_PROJECT.bat truoc.
    pause
    exit /b 1
)

echo Dang khoi dong he thong va tao link Online...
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
