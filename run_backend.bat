@echo off
cd /d "%~dp0"
set YOLO_CHECKS=false
set YOLO_VERBOSE=False
echo Starting Backend Server...
call venv\Scripts\activate.bat
cd backend
python -m src.server
pause
