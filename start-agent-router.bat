@echo off
set "ROOT=%~dp0"
title LocalAI Router (http://127.0.0.1:8080/v1)
echo OpenAI API : http://127.0.0.1:8080/v1
"%ROOT%bin\llama-cpp\llama-server.exe" ^
  --models-preset "%ROOT%models-preset.ini" ^
  --models-max 1 ^
  --host 127.0.0.1 ^
  --port 8080
pause
