@echo off
set VENV_PYTHON="%~dp0venv\Scripts\python.exe"
echo [LAUNCHER] Starting Cyber-Cube Painter using Virtual Environment (Python 3.13)...
%VENV_PYTHON% hand_cube_painter.py
pause
