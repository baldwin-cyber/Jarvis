$ErrorActionPreference='Continue'
$root = 'C:\Users\WantaBlack\Desktop\Jarvis'
$p = Join-Path $root 'tools\_cleanup7.ps1'
if (Test-Path $p) { Remove-Item $p -Force; Write-Output 'silindi: tools\_cleanup7.ps1' }
