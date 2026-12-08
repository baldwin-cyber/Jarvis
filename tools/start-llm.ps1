param([string]$Model = "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf", [string]$Ctx = "16384", [string]$Threads = "4")
$ErrorActionPreference = "Continue"
$root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$model = Join-Path $root ("models\" + $Model)
if (-not (Test-Path $model)) { Write-Output ("HATA: model yok -> " + $model); exit 1 }
Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 3
$out = Join-Path $root "logs\llama-server.log"
$err = Join-Path $root "logs\llama-server.err.log"
$p = Start-Process -FilePath (Join-Path $root "runtime\llama-server.exe") -ArgumentList @("-m",$model,"-t",$Threads,"-c",$Ctx,"--cache-type-k","q8_0","--cache-type-v","q8_0","--parallel","1","--host","127.0.0.1","--port","8080","--flash-attn","auto","--cont-batching") -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
Write-Output ("LLM sunucusu: " + $Model + " ctx=" + $Ctx + " PID " + $p.Id)
for ($i=0; $i -lt 90; $i++) {
  try { $m = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/models" -TimeoutSec 5; Write-Output ("  API AYAKTA (" + ($i*2) + " sn)"); break } catch { Start-Sleep -Seconds 2 }
}
$os = Get-CimInstance Win32_OperatingSystem
Write-Output ("  RAM bos: " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB")
