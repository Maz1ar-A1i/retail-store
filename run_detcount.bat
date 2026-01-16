@echo off
cd /d "%~dp0"
echo [1/3] Activating Virtual Environment...
call venv\Scripts\activate
if %errorlevel% neq 0 (
    echo Error: Failed to activate venv.
    pause
    exit /b
)

echo [2/3] Virtual Environment Activated.
echo [3/3] Starting DetCount... (This may take a moment to load AI models)
cd backend
python -m src.main
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Application crashed with code %errorlevel%
)
pause
