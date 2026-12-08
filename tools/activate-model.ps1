$ErrorActionPreference = "Continue"
$Root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$Model = Join-Path $Root "models\gemma-3-4b-it-Q4_K_M.gguf"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Write-Output "=== 1) Model dosyasi dogrulanuyor ==="
if (-not (Test-Path $Model)) { Write-Output "[HATA] Model bulunamadi: $Model"; exit 1 }
$local = (Get-Item $Model).Length
Write-Output ("  Yerel boyut : " + [math]::Round($local/1MB,1) + " MB (" + $local + " byte)")
try {
  $tr = (curl.exe -sS -L --max-time 45 "https://huggingface.co/api/models/ggml-org/gemma-3-4b-it-GGUF/tree/main" | Out-String) | ConvertFrom-Json
  $f = $tr | Where-Object { $_.path -eq "gemma-3-4b-it-Q4_K_M.gguf" }
  if ($f) {
    Write-Output ("  HF boyut    : " + [math]::Round($f.size/1MB,1) + " MB (" + $f.size + " byte)")
    if ($f.size -eq $local) { Write-Output "  [OK] Boyut eslesti - dosya tam." } else { Write-Output "  [UYARI] Boyut uyusmuyor, indirme eksik olabilir." }
  }
} catch { Write-Output ("  HF kontrolu atlandi: " + $_.Exception.Message) }

Write-Output "=== 2) Eski sunucu kapatiliyor ==="
Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue; Write-Output ("  durduruldu PID " + $_.Id) }
Start-Sleep -Seconds 2

Write-Output "=== 3) Sunucu baslatiliyor (Gemma 3 4B Q4_K_M) ==="
$out = Join-Path $LogDir "llama-server.log"
$err = Join-Path $LogDir "llama-server.err.log"
$p = Start-Process -FilePath (Join-Path $Root "runtime\llama-server.exe") -ArgumentList @("-m",$Model,"-t","4","-c","4096","--host","127.0.0.1","--port","8080","--flash-attn","auto") -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
Write-Output ("  PID " + $p.Id)

Write-Output "=== 4) API ayakta mi? ==="
$ok = $false
for ($i=0; $i -lt 90; $i++) {
  try { $m = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/models" -TimeoutSec 5; Write-Output ("  API AYAKTA (" + ($i*2) + " sn) -> " + $m.data[0].id); $ok = $true; break } catch { Start-Sleep -Seconds 2 }
}
if (-not $ok) { Write-Output "  [HATA] Sunucu ayaga kalkmadi"; Get-Content $err -Tail 20 | ForEach-Object { $_.ToString() }; exit 1 }

Write-Output "=== 5) Saglik kontrolu + hiz testi ==="
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\health-check.ps1")

Write-Output "=== 6) Turkce sohbet testi ==="
& python (Join-Path $Root "scripts\chat.py") --no-stream -n 60 -p "Turkce, iki cumleyle kendini tanit."
