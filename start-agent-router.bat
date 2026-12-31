@echo off
set "ROOT=%~dp0"
title LocalAI Router (http://127.0.0.1:8080/v1)
if not exist "%ROOT%bin\llama-cpp\llama-server.exe" (
    echo [HATA] llama-server.exe bulunamadi: %ROOT%bin\llama-cpp\llama-server.exe
    echo Web arayuzundeki Model Hub uzerinden llama.cpp kurulumunu yapabilirsiniz
    echo veya https://github.com/ggml-org/llama.cpp/releases adresinden indirin.
    pause
    exit /b 1
)
if not exist "%ROOT%models-preset.ini" (
    echo [HATA] models-preset.ini bulunamadi.
    echo models-preset.example.ini dosyasini models-preset.ini olarak kopyalayin
    echo veya Web arayuzundeki Model Hub ile model indirin.
    pause
    exit /b 1
)
echo OpenAI API : http://127.0.0.1:8080/v1
"%ROOT%bin\llama-cpp\llama-server.exe" ^
  --models-preset "%ROOT%models-preset.ini" ^
  --models-max 1 ^
  --host 127.0.0.1 ^
  --port 8080
pause
