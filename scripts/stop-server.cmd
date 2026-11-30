@echo off
REM JARVIS - llama-server durdurur
taskkill /IM llama-server.exe /F >nul 2>&1
if errorlevel 1 (
  echo [i] Calisan llama-server bulunamadi.
) else (
  echo [OK] llama-server durduruldu.
)
timeout /t 2 >nul
