@echo off
set "ROOT=%~dp0"
title Qwythos-9B-v2 Fast Uncensored Agent (http://127.0.0.1:8080/v1)
if not exist "%ROOT%bin\llama-cpp\llama-server.exe" (
    echo [HATA] llama-server.exe bulunamadi: %ROOT%bin\llama-cpp\llama-server.exe
    echo Web arayuzundeki Model Hub uzerinden llama.cpp kurulumunu yapabilirsiniz.
    pause
    exit /b 1
)
if not exist "%ROOT%models\Qwythos-9B-v2-MTP-Q4_K_M.gguf" (
    echo [HATA] Model bulunamadi: %ROOT%models\Qwythos-9B-v2-MTP-Q4_K_M.gguf
    echo Lutfen .gguf dosyasini models\ klasorune koyun veya Model Hub kullanin.
    pause
    exit /b 1
)
echo ============================================================
echo  Qwythos-9B-v2 (MTP-Q4_K_M) - Fast Local Mode
echo  OpenAI API : http://127.0.0.1:8080/v1
echo  Web Chat   : http://127.0.0.1:8080
echo  Model ID   : qwythos-9b-v2
echo ============================================================
"%ROOT%bin\llama-cpp\llama-server.exe" ^
  -m "%ROOT%models\Qwythos-9B-v2-MTP-Q4_K_M.gguf" ^
  --alias "qwythos-9b-v2" ^
  --host 127.0.0.1 ^
  --port 8080 ^
  -ngl 99 ^
  -np 1 ^
  -c 32768 ^
  -ctk q8_0 ^
  -ctv q8_0 ^
  -fa on ^
  --jinja ^
  --spec-type draft-mtp ^
  --spec-draft-n-max 2 ^
  --temp 0.6 ^
  --top-p 0.95 ^
  --top-k 20 ^
  --repeat-penalty 1.05
pause
