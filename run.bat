@echo off
setlocal
cd /d "%~dp0"

set VENV_PYTHON="venv\Scripts\python.exe"

if not exist %VENV_PYTHON% (
    echo [LAUNCHER] Virtual environment not found. Initializing...
    
    :: Try Python 3.13 first as it's targeted
    py -3.13 --version >nul 2>&1
    if %errorlevel% equ 0 (
        echo [LAUNCHER] Creating venv with Python 3.13...
        py -3.13 -m venv venv
    ) else (
        echo [LAUNCHER] Python 3.13 not found via 'py -3.13'. Trying 'python'...
        python -m venv venv
    )
    
    if not exist %VENV_PYTHON% (
        echo [ERROR] Failed to create virtual environment. Please install Python.
        pause
        exit /b 1
    )
    
    echo [LAUNCHER] Installing dependencies from requirements.txt...
    %VENV_PYTHON% -m pip install -r requirements.txt
)

echo [LAUNCHER] Starting Cyber-Cube Painter using Virtual Environment...
%VENV_PYTHON% hand_cube_painter.py
if %errorlevel% neq 0 (
    echo [ERROR] Application exited with error code %errorlevel%
    pause
)
endlocal

