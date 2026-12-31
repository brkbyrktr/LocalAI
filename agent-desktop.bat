@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
call "%ROOT%setup-venv.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%desktop_app.py" %*
