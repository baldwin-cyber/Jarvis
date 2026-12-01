$ErrorActionPreference='Continue'
$root = 'C:\Users\WantaBlack\Desktop\Jarvis'
foreach ($f in @('tools\_readme_gemini.md','tools\_splice_readme.py','tools\_cleanup4.ps1','tools\_cleanup3.ps1')) {
  $p = Join-Path $root $f
  if (Test-Path $p) { Remove-Item $p -Force; Write-Output ("silindi: " + $f) }
}
