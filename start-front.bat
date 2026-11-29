@echo off
setlocal
cd /d "%~dp0jiuwenswarm\channels\web\frontend"

echo ==================================================
echo   Genesis Worker OpenJiuwen - Frontend Dev Launcher
echo ==================================================
echo.

echo [1/2] Checking frontend dependencies...
if not exist "node_modules\.bin\vite.cmd" (
    echo Frontend dependencies missing or incomplete. Running npm ci...
    call npm ci
    if errorlevel 1 (
        echo [ERROR] npm ci failed!
        pause
        exit /b 1
    )
) else (
    echo Frontend dependencies already installed.
)

echo [2/2] Starting frontend dev server (HMR enabled)...
echo Close this window or press Ctrl+C to stop frontend.
echo Web URL: http://localhost:5173
echo.
call npm run dev

echo.
echo Frontend exited.
pause
