$ErrorActionPreference='Continue'
$src='C:\Users\WantaBlack\Desktop\Jarvis-Kaynak'
$token=(Get-Content 'C:\Users\WantaBlack\Desktop\github_token.txt' -Raw).Trim()
$h=@{ Authorization="Bearer $token"; Accept="application/vnd.github+json"; "X-GitHub-Api-Version"="2022-11-28" }
$me=Invoke-RestMethod -Uri "https://api.github.com/user" -Headers $h -TimeoutSec 45
Push-Location $src
$remote="https://github.com/" + $me.login + "/Jarvis.git"
if ((git remote 2>&1 | Out-String) -match "origin") { git remote set-url origin $remote } else { git remote add origin $remote }
git add -A
$msg = "Jarvis v1.9.0: cevrimdisi (yerel model) ceviri kalitesi duzeltmesi - 10 dilde gidis-donus olcum araci (tools/test-offline-translate.py, esik 70); baz cizgi 58.8/100 -> 83.7/100 (+24.9), 30/30 basarili; yerel istem kisa ve tek dilli + kaynak dili yazili + word-for-word, sicaklik 0.0, repeat/frequency ceza; echo (ayni ceviri) ve reddetme metni tespiti + tekrar deneme; 19 dilin kelime listesi dengeye getirildi; llm.py repeat_penalty/frequency_penalty destegi"
git commit -q -m $msg 2>&1 | Out-Null
$b64=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 4 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output '--- log ---'
git -C $src log --oneline | Select-Object -First 4
