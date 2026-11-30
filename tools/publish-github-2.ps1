$ErrorActionPreference = "Continue"
$src  = "C:\Users\WantaBlack\Desktop\Jarvis-Kaynak"
$tokFile = "C:\Users\WantaBlack\Desktop\github_token.txt"
$token = (Get-Content $tokFile -Raw).Trim()
$headers = @{ Authorization = "Bearer $token"; Accept = "application/vnd.github+json"; "X-GitHub-Api-Version" = "2022-11-28" }
$me = Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $headers -TimeoutSec 45
Write-Output ("kullanici: " + $me.login)
$repoName = "Jarvis"
try { $r = Invoke-RestMethod -Uri ("https://api.github.com/repos/" + $me.login + "/" + $repoName) -Headers $headers -TimeoutSec 30; Write-Output ("repo: " + $r.html_url + " | private=" + $r.private) } catch { Write-Output ("repo YOK: " + $_.Exception.Message) }
Push-Location $src
$remote = "https://github.com/" + $me.login + "/" + $repoName + ".git"
$remotes = git remote 2>&1 | Out-String
if ($remotes -match "origin") { git remote set-url origin $remote } else { git remote add origin $remote }
Write-Output ("remote: " + (git remote get-url origin))
git add -A
git commit -q -m "Jarvis kaynak kodu: 3D orb, SQLite hafiza, onayli komut motoru, llama.cpp altyapisi" 2>&1 | Out-Null
$b64 = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 8 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output "=== Bitti ==="