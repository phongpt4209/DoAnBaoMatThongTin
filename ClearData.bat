@echo off
chcp 65001 >nul
title Don dep Du lieu Thu nghiem (CSE Cloud Storage)
cd /d "%~dp0"

echo ========================================================
echo   DON DEP DU LIEU THU NGHIEM & KHOI PHUC TRANG THAI SACH
echo ========================================================
echo Canh bao: Hanh dong nay se xoa toan bo tai khoan, khoa RSA
echo va cac tep da tai len Cloud truoc do de chuan bi demo moi.
echo.
pause

echo [1/3] Dang dung cac dich vu dang chay (Server, UI, Docker)...
taskkill /FI "WINDOWTITLE eq Metadata Server*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Client Web UI*" /F >nul 2>&1
docker compose down >nul 2>&1

echo [2/3] Dang xoa cac thu muc va tep du lieu tam...
if exist "downloads" rmdir /s /q "downloads"
if exist "minio_data" rmdir /s /q "minio_data"
if exist "client_keystore" rmdir /s /q "client_keystore"
if exist "__pycache__" rmdir /s /q "__pycache__"
if exist "metadata.db" del /f /q "metadata.db"
if exist "Hop_dong_kinh_te_2026.txt" del /f /q "Hop_dong_kinh_te_2026.txt"

echo [3/3] Hoan tat! Du an da sach se va nhe nhang.
echo Ban co the chay lai START_DEMO.bat de bat dau phien demo moi.
pause