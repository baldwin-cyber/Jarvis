@echo off
REM ============================================================
REM  JARVIS - Yonetici Temizligi (UAC isteyecek)
REM  Intel DSA / Energy Server / GameLoop servislerini kapatir,
REM  sayfa dosyasini otomatik yonetime alir, kalan gorevleri kapatir.
REM ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0admin-cleanup.ps1"
echo.
echo Admin temizligi bitti. Detay icin: C:\Users\WantaBlack\Desktop\Jarvis\logs\admin-cleanup-*.log
pause