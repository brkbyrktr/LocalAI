@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
"%ROOT%.venv\Scripts\python.exe" "%ROOT%local_agent.py" %*
pause
