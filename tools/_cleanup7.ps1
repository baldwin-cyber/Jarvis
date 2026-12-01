$ErrorActionPreference='Continue'
$root = 'C:\Users\WantaBlack\Desktop\Jarvis'
foreach ($f in @('exe_testi.py','exe_testi2.py','son_test.py')) {
  $p = Join-Path $root ('workspace\' + $f)
  if (Test-Path $p) { Remove-Item $p -Force; Write-Output ("silindi: workspace\" + $f) }
}
foreach ($f in @('tools\_cleanup6.ps1')) {
  $p = Join-Path $root $f
  if (Test-Path $p) { Remove-Item $p -Force; Write-Output ("silindi: " + $f) }
}
