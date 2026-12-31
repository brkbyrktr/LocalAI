@echo off
set "ROOT=%~dp0"
set "PY=%ROOT%.venv\Scripts\python.exe"
set "PYW=%ROOT%.venv\Scripts\pythonw.exe"

if exist "%PY%" goto :check_deps

echo ============================================================
echo  LocalAI Studio - First-Time Setup / Ilk Kurulum
echo  .venv bulunamadi, sanal ortam otomatik olusturuluyor...
echo ============================================================

set "SYS_PY="
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 set "SYS_PY=py -3"
)
if defined SYS_PY goto :create_venv

where python >nul 2>&1
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
    if not errorlevel 1 set "SYS_PY=python"
)
if defined SYS_PY goto :create_venv

where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 set "SYS_PY=py -3"
)
if defined SYS_PY goto :create_venv

where python >nul 2>&1
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 set "SYS_PY=python"
)
if defined SYS_PY goto :create_venv

echo.
echo [HATA] Python 3.12+ bulunamadi / Python 3.12+ not found.
echo Lutfen https://www.python.org/downloads/ adresinden Python 3.12+ kurun
echo ve kurulum sirasinda "Add python.exe to PATH" secenegini isaretleyin.
echo.
exit /b 1

:create_venv
echo Python bulundu: %SYS_PY%
%SYS_PY% -m venv "%ROOT%.venv"
if errorlevel 1 (
    echo [HATA] Sanal ortam olusturulamadi: %ROOT%.venv
    exit /b 1
)
goto :install_deps

:check_deps
"%PY%" -c "import httpx, starlette, uvicorn, websockets, openai, mcp, segno" >nul 2>&1
if not errorlevel 1 exit /b 0
echo Eksik Python paketleri tespit edildi, yukleniyor...

:install_deps
if not exist "%ROOT%requirements.txt" (
    echo [HATA] requirements.txt bulunamadi: %ROOT%requirements.txt
    exit /b 1
)
"%PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :pip_install

where uv >nul 2>&1
if not errorlevel 1 goto :uv_install

"%PY%" -m ensurepip --upgrade >nul 2>&1
if errorlevel 1 (
    echo [HATA] pip bulunamadi ve uv yuklu degil.
    exit /b 1
)

:pip_install
"%PY%" -m pip install --upgrade pip
if errorlevel 1 (
    echo [HATA] pip guncellenemedi.
    exit /b 1
)
"%PY%" -m pip install -r "%ROOT%requirements.txt"
if errorlevel 1 (
    echo [HATA] Bagimliliklar yuklenemedi ^(requirements.txt^).
    exit /b 1
)
goto :done

:uv_install
uv pip install --python "%PY%" -r "%ROOT%requirements.txt"
if errorlevel 1 (
    echo [HATA] uv ile bagimliliklar yuklenemedi ^(requirements.txt^).
    exit /b 1
)

:done
echo.
echo Kurulum tamamlandi! / Setup complete!
echo.
exit /b 0
