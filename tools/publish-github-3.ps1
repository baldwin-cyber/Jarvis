$ErrorActionPreference='Continue'
$src='C:\Users\WantaBlack\Desktop\Jarvis-Kaynak'
$token=(Get-Content 'C:\Users\WantaBlack\Desktop\github_token.txt' -Raw).Trim()
$h=@{ Authorization="Bearer $token"; Accept="application/vnd.github+json"; "X-GitHub-Api-Version"="2022-11-28" }
$me=Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $h -TimeoutSec 45
Write-Output ("kullanici: " + $me.login)
Push-Location $src
$remote="https://github.com/" + $me.login + "/Jarvis.git"
if ((git remote 2>&1 | Out-String) -match "origin") { git remote set-url origin $remote } else { git remote add origin $remote }
git add -A
git commit -q -m "Jarvis v1.2: Qwen2.5-1.5B aktif model (9x hiz), prompt butcesi 519->164 token, parser guclendirme (satir ici komut + ic ice kod blogu)" 2>&1 | Out-Null
$b64=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 6 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output '--- log ---'
git -C $src log --oneline | Select-Object -First 3
