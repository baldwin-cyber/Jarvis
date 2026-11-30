$ErrorActionPreference='Continue'
$root = 'C:\Users\WantaBlack\Desktop\Jarvis'
foreach ($f in @('tools\diag.py','tools\probe-variants.py','tools\raw-probe.py','tools\token-count.py','tools\_prompt_block.txt')) {
  $p = Join-Path $root $f
  if (Test-Path $p) { Remove-Item $p -Force; Write-Output ("silindi: " + $f) }
}
$w = Join-Path $root 'workspace\calisma_klasoru'
if (Test-Path $w) { Remove-Item $w -Recurse -Force; Write-Output 'silindi: workspace\calisma_klasoru' }
Copy-Item (Join-Path $root 'tools\_repo_README.md') (Join-Path $root 'README.md') -Force
Write-Output 'README.md guncellendi (1.5B bilgisi eklendi)'
Write-Output '--- workspace icerigi ---'
Get-ChildItem (Join-Path $root 'workspace') -Recurse -File -EA SilentlyContinue | ForEach-Object { $_.FullName.Replace($root,'') }
Write-Output '--- tools icerigi (py) ---'
Get-ChildItem (Join-Path $root 'tools') -Filter '*.py' | Select-Object -ExpandProperty Name
