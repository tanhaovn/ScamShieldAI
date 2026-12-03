@echo off
setlocal
title Scam Detector - Online
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Du an chua duoc cai dat moi truong Python.
    echo Hay nhap dup SETUP_PROJECT.bat truoc.
    pause
    exit /b 1
)

echo Dang khoi dong he thong va tao link Online...
echo Dung link HTTPS co dinh mien phi cua tai khoan ngrok.
echo Lan dau can cau hinh NGROK_AUTHTOKEN trong .env.
echo Che do nay chay AI tren may nay; ngrok chi tao link truy cap tu Internet.
echo Day khong phai trien khai backend len may chu cloud. Can giu may va cua so nay mo.
".venv\Scripts\python.exe" -u scripts\run_online.py --provider ngrok %*
set "ONLINE_EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%ONLINE_EXIT_CODE%"=="0" (
    echo [LOI] Khong the duy tri che do online. Xem thong bao o tren.
    echo Log chi tiet: runtime\online-backend.log va runtime\online-ngrok.log
) else (
    echo He thong da dung.
)
pause
exit /b %ONLINE_EXIT_CODE%
