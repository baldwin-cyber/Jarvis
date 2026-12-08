# Jarvis tasinabilir paket (arkadaslara gondermek icin).
# Kullanim: powershell -ExecutionPolicy Bypass -File tools\paket-portable.ps1
# Sonuc: Jarvis-Tasinar klasoru (exe + app + runtime + model + ilk acilis metni)
param(
    [string]$Hedef = "",
    [string]$Model = "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
    [switch]$Model Dahil
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Hedef) { $Hedef = Join-Path $root "Jarvis-Tasinar" }
Write-Output ("Hedef klasor: " + $Hedef)
if (Test-Path $Hedef) { Remove-Item -Recurse -Force $Hedef }
New-Item -ItemType Directory -Path $Hedef | Out-Null

# 1) Ana dosyalar
foreach ($ad in @("Jarvis.exe", "run-jarvis.cmd", "README.md", "Jarvis.spec")) {
    $kaynak = Join-Path $root $ad
    if (Test-Path $kaynak) { Copy-Item $kaynak -Destination $Hedef -Force }
}

# 2) Uygulama modulleri (app klasoru exe'nin yaninda olmali)
$appHedef = Join-Path $Hedef "app"
New-Item -ItemType Directory -Path $appHedef | Out-Null
Copy-Item (Join-Path $root "app\*.py") -Destination $appHedef -Force
Copy-Item (Join-Path $root "app\static") -Destination $appHedef -Recurse -Force
if (Test-Path (Join-Path $root "app\systems_catalog.json")) {
    Copy-Item (Join-Path $root "app\systems_catalog.json") -Destination $appHedef -Force
}

# 3) Runtime (llama-server ve dll dosyalari)
$rtHedef = Join-Path $Hedef "runtime"
New-Item -ItemType Directory -Path $rtHedef | Out-Null
Copy-Item (Join-Path $root "runtime\*.exe") -Destination $rtHedef -Force
Copy-Item (Join-Path $root "runtime\*.dll") -Destination $rtHedef -Force

# 4) Ikon
if (Test-Path (Join-Path $root "assets")) {
    Copy-Item (Join-Path $root "assets") -Destination $Hedef -Recurse -Force
}

# 5) Model (istege bagli - degilse ilk acilista otomatik indirilir)
if ($Model Dahil) {
    $modelYol = Join-Path (Join-Path $root "models") $Model
    if (Test-Path $modelYol) {
        New-Item -ItemType Directory -Path (Join-Path $Hedef "models") | Out-Null
        Copy-Item $modelYol -Destination (Join-Path $Hedef "models") -Force
        Write-Output ("Model eklendi: " + $Model)
    } else {
        Write-Output ("Model bulunamadi (ilk acilista indirilecek): " + $Model)
    }
}

# 6) Veri klasoru (bos)
New-Item -ItemType Directory -Path (Join-Path $Hedef "data") | Out-Null
New-Item -ItemType Directory -Path (Join-Path $Hedef "logs") | Out-Null

# 7) Ilk acilis metni
$metin = @"
JARVIS - TASINABILIR PAKET
=========================

NASIL BASLATILIR
  1) Bu klasoru bir yere kopyalayin (orn. BelgelerimJarvis).
  2) Jarvis.exe dosyasina CIFT TIKLAYIN.
  3) Ilk acilista "Sistem Taramasi" ekrani gelir:
     CPU, RAM ve GPU okunur; cihazina uygun model ve baglam secilir.
     "Modeli Indir" ile model otomatik indirilir (1.5B - 4B, 1-4 GB).
  4) Indirme bitince "Kurulumu Tamamla" ile baslayin.

GEREKENLER
  - Windows 10/11 (x64)
  - Internet (ilk kurulumda model indirmek icin)
  - 4 GB+ bos disk, 4 GB+ RAM

NOTLAR
  - Model indirmesi Hugging Face uzerinden yapilir; internet kesilirse
    model onceden indirilmis olmalidir.
  - Uygulama tamamen yerel calisir; sohbet modeli bilgisayarinda,
    ek araclar (hava, doviz, haber) internetten canli veri alir.
  - Sistem temizligi araci sadece guvenli klasorleri temizler;
    Belgeler, Masaustu, Indirilenler ve uygulamalara dokunmaz.
"@
Set-Content -Path (Join-Path $Hedef "ILK-ACILIS.txt") -Value $metin -Encoding UTF8

# 8) Baslatma kisayolu
$cmd = @"
@echo off
cd /d "%~dp0"
start "" Jarvis.exe
"@
Set-Content -Path (Join-Path $Hedef "BASLAT.cmd") -Value $cmd -Encoding ASCII

$toplam = (Get-ChildItem -Recurse -File $Hedef | Measure-Object Length -Sum).Sum
Write-Output ("Paket hazir: " + $Hedef)
Write-Output ("Boyut: " + [math]::Round($toplam/1MB,1) + " MB")
