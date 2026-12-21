@echo off
setlocal
title AdimAdim AI Launcher
cd /d "%~dp0"

echo ============================================
echo   AdimAdim AI - Baslatici
echo ============================================

if not exist "backend\.venv\Scripts\python.exe" (
    echo [HATA] backend\.venv bulunamadi. Once backend dizininde 'uv sync' calistirin.
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [HATA] frontend\node_modules bulunamadi. Once frontend dizininde 'npm install' calistirin.
    pause
    exit /b 1
)

if not exist "backend\.env" (
    echo [BILGI] backend\.env bulunamadi - mock modda baslatiliyor.
    echo         Gercek Gemini icin .env.example dosyasini backend\.env olarak kopyalayip GEMINI_API_KEY girin.
)

if "%BACKEND_URL%"=="" set "BACKEND_URL=http://127.0.0.1:8000"
if "%INTERNAL_TOKEN%"=="" set "INTERNAL_TOKEN=dev-internal-token-change-me"
if "%BETTER_AUTH_URL%"=="" set "BETTER_AUTH_URL=http://localhost:3000"

echo [1/3] Backend baslatiliyor (http://127.0.0.1:8000)...
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
    echo [BILGI] Port 8000 zaten kullanimda, mevcut backend kullaniliyor.
) else (
    start "AdimAdim AI - Backend" cmd /s /k "cd /d "%~dp0backend" && ".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
)

echo Backend saglik kontrolu bekleniyor...
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8000/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"
if errorlevel 1 (
    echo [UYARI] Backend henuz yanit vermedi. Acilan Backend penceresindeki loglari kontrol edin.
) else (
    echo Backend hazir.
)

echo [2/3] Frontend baslatiliyor (http://localhost:3000)...
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
    echo [BILGI] Port 3000 zaten kullanimda, mevcut frontend kullaniliyor.
) else (
    if exist "frontend\.next\BUILD_ID" (
        start "AdimAdim AI - Frontend" cmd /s /k "cd /d "%~dp0frontend" && set "BACKEND_URL=%BACKEND_URL%" && set "INTERNAL_TOKEN=%INTERNAL_TOKEN%" && set "BETTER_AUTH_URL=%BETTER_AUTH_URL%" && npm run start -- -p 3000 -H localhost"
    ) else (
        echo [BILGI] Production build yok, dev modda baslatiliyor...
        start "AdimAdim AI - Frontend" cmd /s /k "cd /d "%~dp0frontend" && set "BACKEND_URL=%BACKEND_URL%" && set "INTERNAL_TOKEN=%INTERNAL_TOKEN%" && set "BETTER_AUTH_URL=%BETTER_AUTH_URL%" && npm run dev -- -p 3000 -H localhost"
    )
)

echo Frontend hazirlanmasi bekleniyor...
powershell -NoProfile -Command "for ($i=0; $i -lt 40; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing 'http://localhost:3000/' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"
if errorlevel 1 (
    echo [UYARI] Frontend henuz yanit vermedi. Acilan Frontend penceresindeki loglari kontrol edin.
) else (
    echo Frontend hazir.
)

echo [3/3] Tarayici aciliyor: http://localhost:3000
start "" "http://localhost:3000"

echo.
echo Sistem baslatildi. Durdurmak icin stop.bat calistirin veya acilan iki pencereyi kapatin.
timeout /t 4 >nul
endlocal
