@echo off
cd /d "%~dp0frontend"
if %errorlevel% neq 0 (
    echo [ERROR] Could not find 'frontend' directory.
    pause
    exit /b
)

echo [DetCount] Starting Dashboard...
call npm run dev
if %errorlevel% neq 0 (
    echo [ERROR] npm run dev failed. Check if 'npm install' was run.
    pause
)
pause
