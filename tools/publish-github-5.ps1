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
$msg = "Jarvis v1.8: Faz 3 - alt ajanlar + dil katmani + egitim - Sohbet Muhafizi (sohbet mi gorev mi) ve Komut Avcisi (eylem + hedef) alt ajanlari; 157 dil dil tespiti (52 yazi sistemi, sifir bagimlilik) ve TR<->EN ceviri katmani (kod korumali, onbellekli); saf-python lojistik regresyon egitimi (300 ornek, 0.69 sn, test %96.7); 6 yeni API ucu; arayuzde DIL/TUR gostergeleri ve Dil:TR->EN anahtari; 7 gercek hata duzeltildi (Gemini ceviri imzasi NameError, 3-arguman TypeError, async icinde engelleyici cagri, kod maskesi chr(1), yol/uzanti ayristirma, Farsi-Arapca esitligi); test-agents.py 148/148, test-phase1.py 10/10, test-phase2.py 14/14"
git commit -q -m $msg 2>&1 | Out-Null
$b64=[Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($me.login + ":" + $token))
git -c "http.extraheader=Authorization: Basic $b64" push -u origin main 2>&1 | Select-Object -Last 8 | ForEach-Object { $_.ToString() }
Pop-Location
Write-Output '--- log ---'
git -C $src log --oneline | Select-Object -First 3
