@echo off
set "ROOT=%~dp0"
title Qwen3.6-35B-A3B Heretic Smart Uncensored Vision Agent (http://127.0.0.1:8080/v1)
if not exist "%ROOT%bin\llama-cpp\llama-server.exe" (
    echo [HATA] llama-server.exe bulunamadi: %ROOT%bin\llama-cpp\llama-server.exe
    echo Web arayuzundeki Model Hub uzerinden llama.cpp kurulumunu yapabilirsiniz.
    pause
    exit /b 1
)
if not exist "%ROOT%models\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-APEX-I-Compact.gguf" (
    echo [HATA] Model bulunamadi: %ROOT%models\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-APEX-I-Compact.gguf
    echo Lutfen .gguf dosyasini models\ klasorune koyun veya Model Hub kullanin.
    pause
    exit /b 1
)
echo ============================================================
echo  Qwen3.6-35B-A3B Heretic + Vision (mmproj)
echo  OpenAI API : http://127.0.0.1:8080/v1
echo  Web Chat   : http://127.0.0.1:8080
echo  Model ID   : qwen3.6-35b-a3b-heretic
echo ============================================================
"%ROOT%bin\llama-cpp\llama-server.exe" ^
  -m "%ROOT%models\Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-APEX-I-Compact.gguf" ^
  --mmproj "%ROOT%models\mmproj-Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-APEX-F16.gguf" ^
  --no-mmproj-offload ^
  --alias "qwen3.6-35b-a3b-heretic" ^
  --host 127.0.0.1 ^
  --port 8080 ^
  -ngl 99 ^
  --cpu-moe ^
  -np 2 ^
  -kvu ^
  -c 65536 ^
  -ctk q8_0 ^
  -ctv q8_0 ^
  -fa on ^
  --jinja ^
  --spec-type draft-mtp ^
  --spec-draft-n-max 2 ^
  --temp 0.6 ^
  --top-p 0.95 ^
  --top-k 20
pause
