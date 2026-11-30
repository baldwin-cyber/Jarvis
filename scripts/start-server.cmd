@echo off
REM ============================================================
REM  JARVIS - Yerel Yapay Zeka Sunucusunu Baslatir
REM  Kullanim: start-server.cmd
REM  NOT: 12 GB RAM'li makinede Chrome kapatmak ~1.3 GB, oyunu kapatmak
REM       ~2.6 GB bosaltir ve hiz 2-3x artar.
REM ============================================================
setlocal enabledelayedexpansion
set "ROOT=%~dp0.."
set "PORT=%JARVIS_PORT%"
if "%PORT%"=="" set "PORT=8080"
set "THREADS=%JARVIS_THREADS%"
if "%THREADS%"=="" set "THREADS=4"
set "CTX=%JARVIS_CTX%"
if "%CTX%"=="" set "CTX=2048"

set "MODEL=%JARVIS_MODEL%"
if "%MODEL%"=="" (
  if exist "%ROOT%\models\gemma-3-4b-it-Q4_K_M.gguf" (
    set "MODEL=%ROOT%\models\gemma-3-4b-it-Q4_K_M.gguf"
  ) else if exist "%ROOT%\models\gemma-2-9b-it-Q4_K_M.gguf" (
    set "MODEL=%ROOT%\models\gemma-2-9b-it-Q4_K_M.gguf"
  ) else (
    set "MODEL=%ROOT%\models\qwen2.5-0.5b-instruct-q4_k_m.gguf"
  )
)

if not exist "%MODEL%" (
  echo [HATA] Model dosyasi bulunamadi: %MODEL%
  echo Indirme: scripts\download-model.ps1
  pause
  exit /b 1
)
if not exist "%ROOT%\runtime\llama-server.exe" (
  echo [HATA] llama-server.exe bulunamadi.
  pause
  exit /b 1
)

echo.
echo  Model    : %MODEL%
echo  Motor    : llama-server (llama.cpp b12856)
echo  Adres    : http://127.0.0.1:%PORT%
echo  Thread   : %THREADS%   Context: %CTX%   Parallel: 1
echo  Kapatmak : scripts\stop-server.cmd
echo.
"%ROOT%\runtime\llama-server.exe" -m "%MODEL%" -t %THREADS% -c %CTX% --parallel 1 --host 127.0.0.1 --port %PORT% --flash-attn auto
endlocal