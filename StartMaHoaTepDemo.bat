@echo off
chcp 65001 >nul
title Khoi dong He thong Luu tru Dam may Ma hoa (CSE)
cd /d "%~dp0"

echo ========================================================
echo   HE THONG LUU TRU DAM MAY MA HOA PHIA NGUOI DUNG (CSE)
echo ========================================================

:: 1. Kiem tra xem Docker Desktop da bat chua
docker info >nul 2>&1
if %errorlevel% neq 0 (
    echo [LOI] Docker Desktop chua duoc bat!
    echo Vui long mo ung dung Docker Desktop, doi khoi dong xong roi chay lai tep nay.
    pause
    exit /b
)

echo [1/3] Dang khoi dong Cloud Storage (Docker S3)...
docker compose up -d

echo [*] Dang doi cong 9000 san sang...
:wait_s3
powershell -Command "if ((Test-NetConnection -ComputerName localhost -Port 9000 -WarningAction SilentlyContinue).TcpTestSucceeded) { exit 0 } else { exit 1 }"
if %errorlevel% neq 0 (
    timeout /t 2 /nobreak >nul
    goto wait_s3
)
echo [OK] Cloud Storage da san sang tai cong 9000!

echo [2/3] Dang khoi dong May chu Metadata (FastAPI - Port 8000)...
start "Metadata Server (Port 8000)" cmd /k ".\.venv\Scripts\python.exe -m uvicorn server:app --port 8000"
timeout /t 2 /nobreak >nul

echo [3/3] Dang mo Giao dien Nguoi dung (Streamlit - Port 8501)...
start "Client Web UI (Port 8501)" cmd /k ".\.venv\Scripts\python.exe -m streamlit run app_ui.py"

echo.
echo [HOAN TAT] Trinh duyet se tu dong mo tai http://localhost:8501
echo Luu y: Vui long khong tat 2 cua so den vua bat len trong qua trinh kiem tra.
pause
