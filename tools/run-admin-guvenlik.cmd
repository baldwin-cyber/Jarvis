@echo off
REM ============================================================
REM  JARVIS - Yonetici guc/guvenlik (UAC isteyecek)
REM  Defender gercek zamanli koruma + hibernation + guc plani
REM  Geri almak icin: run-admin-guvenlik-geri.cmd
REM ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0admin-guvenlik.ps1"
echo.
echo Detay icin: C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis\logs\admin-guvenlik-*.log
pause