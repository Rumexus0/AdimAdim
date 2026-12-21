@echo off
setlocal
echo AdimAdim AI durduruluyor...

taskkill /FI "WINDOWTITLE eq AdimAdim AI - Backend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq AdimAdim AI - Frontend*" /T /F >nul 2>&1

powershell -NoProfile -Command "foreach ($port in 8000, 3000) { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } }"

echo Tamam. Port 8000 ve 3000 temizlendi.
timeout /t 2 >nul
endlocal
