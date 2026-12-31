@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
set "PY=%ROOT%.venv\Scripts\python.exe"
call "%ROOT%setup-venv.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
"%PY%" "%ROOT%local_agent.py" %*
pause
