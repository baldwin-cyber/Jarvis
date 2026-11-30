@echo off
REM ============================================================
REM  JARVIS - Tek tikla: LLM sunucu + yapay zeka asistan arayuzu
REM ============================================================
setlocal enabledelayedexpansion
set "ROOT=%~dp0"
set "MODEL=%JARVIS_MODEL%"
if "%MODEL%"=="" (
  if exist "%ROOT%models\Qwen2.5-1.5B-Instruct-Q4_K_M.gguf" (
    set "MODEL=%ROOT%models\Qwen2.5-1.5B-Instruct-Q4_K_M.gguf"
  ) else if exist "%ROOT%models\gemma-3-4b-it-Q4_K_M.gguf" (
    set "MODEL=%ROOT%models\gemma-3-4b-it-Q4_K_M.gguf"
  ) else if exist "%ROOT%models\gemma-3-4b-it-Q5_K_M.gguf" (
    set "MODEL=%ROOT%models\gemma-3-4b-it-Q5_K_M.gguf"
  ) else (
    set "MODEL=%ROOT%models\qwen2.5-0.5b-instruct-q4_k_m.gguf"
  )
)
set "CTX=%JARVIS_CTX%"
if "%CTX%"=="" set "CTX=16384"

echo ============================================================
echo  JARVIS baslatiliyor
echo  Model : %MODEL%
echo  Baglam: %CTX% token
echo ============================================================

REM --- LLM sunucu ---
if not exist "%ROOT%runtime\llama-server.exe" (
  echo [HATA] llama-server.exe bulunamadi.
  pause
  exit /b 1
)
taskkill /IM llama-server.exe /F >nul 2>&1
timeout /t 2 >nul
start "Jarvis LLM" /min "%ROOT%runtime\llama-server.exe" -m "%MODEL%" -t 4 -c %CTX% --cache-type-k q8_0 --cache-type-v q8_0 --parallel 1 --host 127.0.0.1 --port 8080 --flash-attn auto --cont-batching

echo [1/2] LLM sunucusu bekleniyor...
for /l %%i in (1,1,60) do (
  curl -s -o nul http://127.0.0.1:8080/health && goto :llmok
  timeout /t 2 >nul
)
echo [HATA] LLM sunucusu ayaga kalkmadi.
pause
exit /b 1
:llmok
echo       LLM sunucusu hazir.

echo [2/2] Jarvis arayuzu baslatiliyor...
echo.
echo   -> http://127.0.0.1:8000  (tarayicida ac)
echo   -> API  http://127.0.0.1:8000/docs
echo.
start "" http://127.0.0.1:8000
python -m uvicorn server:app --host 127.0.0.1 --port 8000 --app-dir "%ROOT%app"
endlocal