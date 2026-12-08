# Jarvis kaynak deposu -> GitHub yayin scripti (kanonik, tek kopya).
#
# Kullanim:
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish-github.ps1 -Message "commit mesaji"
#
# Yapar:
#   1) Calisma agacini (Desktop\Jarvis) kaynak agacina (Desktop\Jarvis-Kaynak) senkronlar
#   2) Degisiklikleri commit eder
#   3) GitHub'a push eder
#
# ONCEKI SURUM: publish-github-2 ... publish-github-9 (9 adet tek kullanimlik kopya)
# v1.9.2'de tek script ile birlestirildi.
param(
    [Parameter(Mandatory = $false)]
    [string]$Message = "Jarvis: guncelleme"
)

$ErrorActionPreference = 'Continue'
$src      = 'C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis'
$dst      = 'C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis-Kaynak'
$tokFile  = 'C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\github_token.txt'

if (-not (Test-Path $tokFile)) { Write-Output 'HATA: github_token.txt bulunamadi'; exit 1 }
$token = (Get-Content $tokFile -Raw).Trim()
$headers = @{ Authorization = "Bearer $token"; Accept = "application/vnd.github+json"; "X-GitHub-Api-Version" = "2022-11-28" }
$me = Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $headers -TimeoutSec 45
$remote = "https://github.com/" + $me.login + "/Jarvis.git"
Write-Output ("GitHub kullanici: " + $me.login)

Write-Output '=== 1) Senkron (calisma agaci -> kaynak agaci) ==='
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $src 'tools\sync-kaynak.ps1')

Write-Output '=== 2) Commit + push ==='
Push-Location $dst
if ((git remote 2>&1 | Out-String) -match 'origin') { git remote set-url origin $remote } else { git remote add origin $remote }
git add -A
git commit -q -m $Message 2>&1 | Out-Null
$b64 = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 3 | ForEach-Object { $_.ToString() }
Pop-Location

Write-Output '=== 3) Durum ==='
git -C $dst log --oneline | Select-Object -First 3
$st = git -C $dst status --short
if ($st) { Write-Output 'calisma agaci temiz DEGIL:'; $st } else { Write-Output 'calisma agaci temiz' }
