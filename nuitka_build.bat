@echo off
setlocal enabledelayedexpansion

:: ============================================================
::  RetailStore Nuitka Build Script
::  Entry:   backend\src\server.py  (FastAPI + uvicorn backend)
::  Output:  RetailStore.exe (onefile, standalone)
::  Run from project root: e:\retail-store\
:: ============================================================

cd /d "%~dp0"

echo.
echo ================================================
echo   RetailStore Nuitka Build
echo ================================================
echo.

:: --- Step 1: Activate virtual environment ---
echo [1/4] Activating virtual environment...
call venv\Scripts\activate.bat
if %errorlevel% neq 0 (
    echo [ERROR] Failed to activate virtual environment at venv\Scripts\activate.bat
    echo         Make sure you are running this from e:\retail-store\
    pause
    exit /b 1
)
echo       Done.
echo.

:: --- Step 2: Build React frontend (dist) ---
echo [2/4] Building React frontend...
cd frontend
call npm run build
if %errorlevel% neq 0 (
    echo [ERROR] Frontend build failed. Make sure Node.js and npm are installed.
    echo         Run: npm install  ^(inside the frontend folder^) and try again.
    pause
    exit /b 1
)
cd ..
echo       Done.
echo.

:: --- Step 3: Confirm model files exist ---
echo [3/4] Checking model files...
if not exist "backend\yolov8n.pt" (
    echo [WARNING] backend\yolov8n.pt not found! It will NOT be bundled.
)
if not exist "backend\yolo11n.pt" (
    echo [WARNING] backend\yolo11n.pt not found! It will NOT be bundled.
)
echo       Check complete.
echo.

:: --- Step 3.5: Install / verify all required packages ---
echo [3.5/4] Installing/verifying all required packages in venv...
pip install openpyxl python-multipart python-jose[cryptography] bcrypt --quiet
echo       Done.
echo.

:: --- Step 4: Run Nuitka ---
echo [4/4] Running Nuitka compiler... (This WILL take a long time - 10 to 30+ minutes)
echo       Do NOT close this window.
echo.

:: IMPORTANT: cd into backend so Nuitka can find the 'src' package
cd backend

python -m nuitka ^
src\server.py ^
--standalone ^
--onefile ^
--windows-console-mode=force ^
--output-filename=RetailStore.exe ^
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

:: Save Nuitka exit code BEFORE cd .. resets %errorlevel%
set NUITKA_RESULT=%errorlevel%
cd ..

if %NUITKA_RESULT% neq 0 (
    echo.
    echo [ERROR] Nuitka compilation FAILED with exit code %NUITKA_RESULT%
    echo         Check the output above for specific errors.
    echo.
    pause
    exit /b 1
)

echo.
echo ================================================
echo   BUILD SUCCESSFUL!
echo   Output: dist\RetailStore.exe
echo ================================================
echo.
echo IMPORTANT NOTES for deployment on another PC:
echo   1. RetailStore.exe is fully self-contained.
echo   2. The databases (retail_store.db / detcount.db) are bundled
echo      as initial seeds. On first run they will be extracted.
echo   3. The frontend is bundled inside the exe. The FastAPI
echo      server serves it via StaticFiles on startup.
echo   4. Run RetailStore.exe and open http://localhost:8000
echo      in a browser on the target machine.
echo.
pause
