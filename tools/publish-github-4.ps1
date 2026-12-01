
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
$msg = "Jarvis v1.7: Faz 2 ozellikleri + duzeltmeler - surum gecmisi/geri alma, otomatik yedekleme, enerji profilleri, proje sablonlari, yerel test kosucusu, bagimlilik denetleyici, turkce yazim denetimi, gorev zamanlayici; arayuz 11 sekme; test sekmesi otomatik calistirmaz, denetleyici yanlis pozitifleri duzeltildi (test-phase1.py 10/10, test-phase2.py 14/14)"
git commit -q -m $msg 2>&1 | Out-Null
$b64=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 8 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output '--- log ---'
git -C $src log --oneline | Select-Object -First 3
