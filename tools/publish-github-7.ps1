$ErrorActionPreference='Continue'
$src='C:\Users\WantaBlack\Desktop\Jarvis-Kaynak'
$token=(Get-Content 'C:\Users\WantaBlack\Desktop\github_token.txt' -Raw).Trim()
$h=@{ Authorization="Bearer $token"; Accept="application/vnd.github+json"; "X-GitHub-Api-Version"="2022-11-28" }
$me=Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $h -TimeoutSec 45
Push-Location $src
$remote="https://github.com/" + $me.login + "/Jarvis.git"
if ((git remote 2>&1 | Out-String) -match "origin") { git remote set-url origin $remote } else { git remote add origin $remote }
git add -A
$msg = "Jarvis v1.8.2: belge kriter sayilari guncellendi (test-agents.py 150 kriter; gunluk turkce 21/21, capraz dil 10/10)"
git commit -q -m $msg 2>&1 | Out-Null
$b64=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 4 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output '--- log ---'
git -C $src log --oneline | Select-Object -First 4
