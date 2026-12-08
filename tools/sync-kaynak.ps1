
$ErrorActionPreference = 'Stop'
$SRC = 'C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis'
$DST = 'C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis-Kaynak'

# 1) Uygulama kodu (data klasoru haric - veritabani kopyalanmaz)
Copy-Item "$SRC\app\*.py" "$DST\app\" -Force
# 1a) Sistem kayit defteri katalogu (JSON - *.py degil, ayri kopyalanir)
if (Test-Path "$SRC\app\systems_catalog.json") {
    Copy-Item "$SRC\app\systems_catalog.json" "$DST\app\systems_catalog.json" -Force
    Write-Output '  katalog: app\systems_catalog.json'
}
if (Test-Path "$DST\app\static") { Remove-Item "$DST\app\static" -Recurse -Force }
Copy-Item "$SRC\app\static" "$DST\app\static" -Recurse -Force

# 2) Yeni dosyalar
foreach ($f in @('desktop_main.py','Jarvis.spec','run-jarvis.cmd','README.md','SISTEM-RAPORU.md')) {
    Copy-Item "$SRC\$f" "$DST\$f" -Force
}

# 3) Klasorler
foreach ($d in @('config','scripts','tools','templates','workspace','assets')) {
    if (Test-Path "$SRC\$d") {
        if (Test-Path "$DST\$d") { Remove-Item "$DST\$d" -Recurse -Force }
        Copy-Item "$SRC\$d" "$DST\$d" -Recurse -Force
    }
}

# 3b) Egitim veri seti + siniflandirici modeli (veritabani kopyalanmaz)
if (Test-Path "$SRC\data\agents") {
    if (Test-Path "$DST\data\agents") { Remove-Item "$DST\data\agents" -Recurse -Force }
    New-Item -ItemType Directory -Path "$DST\data" -Force | Out-Null
    Copy-Item "$SRC\data\agents" "$DST\data\agents" -Recurse -Force
    Write-Output '  egitim: data\agents (veri seti + model)'
}

# 3c) Cevrimdisi gidis-donus olcum raporu
$off = "$SRC\data\offline-roundtrip.json"
if (Test-Path $off) {
    New-Item -ItemType Directory -Path "$DST\data" -Force | Out-Null
    Copy-Item $off "$DST\data\offline-roundtrip.json" -Force
    Write-Output '  olcum: data\offline-roundtrip.json'
}

# 3d) Gecici test dosyalari (_onekli) kaynak agacina aktarilmaz
Get-ChildItem $DST -Recurse -File -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like '_*' -and $_.FullName -notmatch '\\.git\\' } |
    Remove-Item -Force -ErrorAction SilentlyContinue

# 4) Temizlik: onbellek, bos zip, test veritabani
Get-ChildItem $DST -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Get-ChildItem $DST -Recurse -File -Include '*.pyc','*.db' -ErrorAction SilentlyContinue | Remove-Item -Force
$zip = "$DST\tools\ollama-portable\ollama-windows-amd64.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
if (Test-Path "$DST\tools\ollama-portable") { Remove-Item "$DST\tools\ollama-portable" -Recurse -Force }
$rd = "$DST\tools\server.py.redirect.txt"
if (Test-Path $rd) { Remove-Item $rd -Force }

# 5) Gelistirme raporu (masaustu kokunden)
$raporKok = Split-Path $SRC -Parent
foreach ($rf in @('Jarvis-Gelistirme-Raporu.md','Jarvis-Gelistirme-Raporu.html')) {
    if (Test-Path "$raporKok\$rf") { Copy-Item "$raporKok\$rf" "$DST\$rf" -Force; Write-Output "  rapor: $rf" }
}

Write-Output '--- SENKRON TAMAM ---'
Get-ChildItem $DST -Recurse -File -Force |
    Where-Object { $_.FullName -notmatch '\\.git\\' } |
    Measure-Object -Property Length -Sum |
    ForEach-Object { "Dosya sayisi: $($_.Count), toplam: $([int]($_.Sum/1KB)) KB" }
Get-ChildItem $DST -Recurse -File -Force |
    Where-Object { $_.FullName -notmatch '\\.git\\' } |
    Sort-Object Length -Descending | Select-Object -First 8 |
    ForEach-Object { "  $($_.FullName.Replace($DST,'')) - $([int]($_.Length/1KB)) KB" }
