@echo off
REM ============================================================
REM  JARVIS - Guvenlik ayarlarini GERI AL (UAC isteyecek)
REM  Defender korumayi geri acar, hibernation geri gelir.
REM ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0admin-guvenlik.ps1" -GeriAl
echo.
pause