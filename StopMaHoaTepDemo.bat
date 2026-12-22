@echo off
cd /d "%~dp0"
taskkill /FI "WINDOWTITLE eq Metadata Server*" /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Client Web UI*" /F >nul 2>&1
docker compose down
echo Da tat toan bo he thong!
pause