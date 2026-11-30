$ErrorActionPreference = "Continue"
$ErrorActionPreference = "Stop"
$src  = "C:\Users\WantaBlack\Desktop\Jarvis"
$dst  = "C:\Users\WantaBlack\Desktop\Jarvis-Kaynak"
$tokFile = "C:\Users\WantaBlack\Desktop\github_token.txt"
if (-not (Test-Path $tokFile)) { Write-Output "TOKEN YOK"; exit 1 }
$token = (Get-Content $tokFile -Raw).Trim()
Write-Output ("Token uzunlugu: " + $token.Length + " karakter")

Write-Output "=== GitHub kimligi ==="
$headers = @{ Authorization = "Bearer $token"; Accept = "application/vnd.github+json"; "X-GitHub-Api-Version" = "2022-11-28" }
$me = Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $headers -TimeoutSec 45
Write-Output ("  kullanici: " + $me.login)

Write-Output "=== Kaynak klasoru hazirlaniyor ==="
New-Item -ItemType Directory -Force -Path $dst | Out-Null
foreach ($item in @("app","scripts","tools","config","workspace","README.md","SISTEM-RAPORU.md","run-jarvis.cmd")) {
  $p = Join-Path $src $item
  if (Test-Path $p) { Copy-Item $p -Destination $dst -Recurse -Force }
}

Write-Output "=== .gitignore ==="
$gi = @("
models/
runtime/
logs/
__pycache__/
*.pyc
*.exe
*.dll
app/data/
workspace/games/
*.zip
")
[System.IO.File]::WriteAllLines((Join-Path $dst ".gitignore"), $gi, [System.Text.Encoding]::UTF8)

Write-Output "=== Repo kontrolu / olusturma ==="
$repoName = "Jarvis"
$exists = $false
try { Invoke-RestMethod -Uri ("https://api.github.com/repos/" + $me.login + "/" + $repoName) -Headers $headers -TimeoutSec 30 | Out-Null; $exists = $true; Write-Output ("  repo zaten var: " + $repoName) } catch { $exists = $false }
if (-not $exists) {
  $body = @{ name=$repoName; description="Jarvis - yerel Yapay Zeka asistani: 3D orb, SQLite hafiza, onayli sistem komutlari, llama.cpp tabanli"; private=$false; auto_init=$false } | ConvertTo-Json
  $repo = Invoke-RestMethod -Uri "https://api.github.com/user/repos" -Method Post -Headers $headers -Body $body -ContentType "application/json" -TimeoutSec 45
  Write-Output ("  OLUSTURULDU: " + $repo.html_url + "  (public: " + (-not $repo.private) + ")")
}

Write-Output "=== Git push ==="
Push-Location $dst
git init -q 2>&1 | Out-Null
git config user.name "WantaBlack"
git config user.email "wanta.black@users.noreply.github.com"
git branch -M main
git add -A
git commit -q -m "Jarvis: yerel YZ asistani - 3D orb, SQLite hafiza, onayli komut motoru, llama.cpp altyapisi"
$b64 = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
$remote = "https://github.com/" + $me.login + "/" + $repoName + ".git"
git remote remove origin 2>&1 | Out-Null
git remote add origin $remote
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output "=== Bitti ==="