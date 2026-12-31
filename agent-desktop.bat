@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%desktop_app.py" %*
