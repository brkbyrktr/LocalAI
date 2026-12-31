@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
set "PY=%ROOT%.venv\Scripts\python.exe"
call "%ROOT%setup-venv.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
"%PY%" -c "import urllib.request, webbrowser; urllib.request.urlopen('http://127.0.0.1:8787/api/ping', timeout=1.5); urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8787/api/wake', data=b'{\"fast\":true}', headers={'Content-Type':'application/json'}), timeout=2); webbrowser.open('http://127.0.0.1:8787')" 2>nul
if %errorlevel%==0 exit /b 0
"%PY%" "%ROOT%supervisor.py" --port 8787 %*
pause
