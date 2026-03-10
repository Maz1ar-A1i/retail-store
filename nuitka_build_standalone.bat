@echo off
setlocal enabledelayedexpansion

:: ============================================================
::  RetailStore Nuitka Build Script (Standalone Mode)
::  This creates a high-performance output folder instead of a laggy onefile.
:: ============================================================

cd /d "%~dp0"

echo.
echo ================================================
echo   RetailStore Nuitka Build (Standalone)
echo ================================================
echo.

echo [1/4] Activating virtual environment...
call venv\Scripts\activate.bat
if %errorlevel% neq 0 (
    echo [ERROR] Failed to activate virtual environment
    pause
    exit /b 1
)
echo       Done.
echo.

echo [2/4] Building React frontend (if needed)...
cd frontend
call npm run build
cd ..
echo       Done.
echo.

echo [3/4] Installing/verifying required packages...
pip install openpyxl python-multipart python-jose[cryptography] bcrypt --quiet
echo       Done.
echo.

echo [4/4] Running Nuitka compiler...
echo       Do NOT close this window.
echo.

cd backend

:: Removed --onefile to stop extraction lag on client PCs
python -m nuitka ^
src\server.py ^
--standalone ^
--windows-console-mode=force ^
--output-dir=..\dist ^
--follow-imports ^
--include-package=src ^
--include-package=fastapi ^
--include-package=uvicorn ^
--include-package=starlette ^
--include-package=pydantic ^
--include-package=pydantic_core ^
--include-package=cv2 ^
--include-package=torch ^
--include-package=torchvision ^
--include-package=ultralytics ^
--include-package=supervision ^
--include-package=mediapipe ^
--include-package=numpy ^
--include-package=pandas ^
--include-package=openpyxl ^
--include-package=bcrypt ^
--include-package=jose ^
--include-package=cryptography ^
--include-package=python_multipart ^
--include-package=google.protobuf ^
--include-package=anyio ^
--include-package=h11 ^
--include-package=click ^
--include-package=tabulate ^
--include-module=uvicorn.main ^
--include-module=uvicorn.config ^
--include-module=uvicorn.loops.auto ^
--include-module=uvicorn.loops.asyncio ^
--include-module=uvicorn.protocols.http.auto ^
--include-module=uvicorn.protocols.http.h11_impl ^
--include-module=uvicorn.lifespan.on ^
--include-module=fastapi.routing ^
--include-module=fastapi.middleware.cors ^
--include-module=fastapi.staticfiles ^
--include-module=starlette.staticfiles ^
--include-module=anyio._backends._asyncio ^
--include-data-file=yolov8n.pt=yolov8n.pt ^
--include-data-file=yolo11n.pt=yolo11n.pt ^
--include-data-file=retail_store.db=retail_store.db ^
--include-data-file=detcount.db=detcount.db ^
--include-data-dir=..\frontend\dist=frontend\dist ^
--include-data-dir=..\venv\Lib\site-packages\mediapipe=mediapipe ^
--include-data-dir=..\venv\Lib\site-packages\ultralytics=ultralytics ^
--include-data-dir=..\venv\Lib\site-packages\torch\lib=torch\lib ^
--include-data-dir=..\venv\Lib\site-packages\cv2=cv2 ^
--nofollow-import-to=tests ^
--nofollow-import-to=pytest

set NUITKA_RESULT=%errorlevel%
cd ..

if %NUITKA_RESULT% neq 0 (
    echo.
    echo [ERROR] Nuitka compilation FAILED
    pause
    exit /b 1
)

echo.
echo ================================================
echo   BUILD SUCCESSFUL!
echo   Output folder: dist\server.dist\
echo ================================================
echo.
echo Next Step:
echo Run Inno Setup Compiler with "retail_store_installer.iss" to generate the Setup.exe for your clients.
echo.
pause
