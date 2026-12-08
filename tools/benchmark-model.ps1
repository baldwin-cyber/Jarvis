param([string]$Model = "gemma-3-4b-it-Q4_K_M.gguf", [string]$Ctx = "16384")
$ErrorActionPreference = "Continue"
$root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$model = Join-Path $root ("models\" + $Model)
if (-not (Test-Path $model)) { Write-Output ("HATA: model yok " + $model); exit 1 }
$tag = $Model.Replace(".gguf","")
$out = Join-Path $root ("logs\bench-" + $tag + ".log")
$err = Join-Path $root ("logs\bench-" + $tag + ".err.log")
Write-Output ("=== BENCHMARK: " + $Model + "  ctx=" + $Ctx + " ===")
Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 3
$p = Start-Process -FilePath (Join-Path $root "runtime\llama-server.exe") -ArgumentList @("-m",$model,"-t","4","-c",$Ctx,"--cache-type-k","q8_0","--cache-type-v","q8_0","--parallel","1","--host","127.0.0.1","--port","8080","--flash-attn","auto") -WindowStyle Hidden -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
for ($i=0; $i -lt 120; $i++) {
  try { Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/models" -TimeoutSec 5 | Out-Null; Write-Output ("  sunucu ayakta (" + ($i*2) + " sn)"); break } catch { Start-Sleep -Seconds 2 }
}
$tests = @(
  @{n="TR-oyun"; p="Turkce olarak, Pygame ile basit 2B platform oyunu yapmanin adimlarini 5 maddede anlat. Kod yazma."},
  @{n="Kod"; p="Python 3.12 icin: bir klasordeki tum .py dosyalarini okuyup her birinin satir sayisini ve toplam satiri donduren kodu yaz. Sadece kod."}
)
foreach ($t in $tests) {
  $body = @{ model="local"; messages=@(@{role="user";content=$t.p}); max_tokens=220; timings_per_token=$true; temperature=0.3 } | ConvertTo-Json -Depth 6
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:8080/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 1200
    $sw.Stop()
    $gen = $r.timings.predicted_n; $genMs = $r.timings.predicted_ms; $pr = $r.timings.prompt_n; $prMs = $r.timings.prompt_ms
    $gTps = if ($genMs -gt 0) { [math]::Round($gen/($genMs/1000),2) } else { 0 }
    $pTps = if ($prMs -gt 0) { [math]::Round($pr/($prMs/1000),2) } else { 0 }
    Write-Output ("  [" + $t.n + "] prompt " + $pr + "tok/" + [math]::Round($prMs/1000,1) + "sn (" + $pTps + " tok/sn) | uretim " + $gen + "tok/" + [math]::Round($genMs/1000,1) + "sn (" + $gTps + " tok/sn) | toplam " + [math]::Round($sw.Elapsed.TotalSeconds,1) + "sn")
    $txt = ($r.choices[0].message.content -replace "\s+"," ")
    Write-Output ("     CEVAP: " + $txt.Substring(0,[Math]::Min(320,$txt.Length)))
  } catch { Write-Output ("  [" + $t.n + "] HATA: " + $_.Exception.Message) }
}
$os = Get-CimInstance Win32_OperatingSystem
$proc = Get-Process -Name "llama-server" -ErrorAction SilentlyContinue
Write-Output ("  RAM: " + [math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1MB,2) + " GB kullanilmis, bos " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB | llama-server " + [math]::Round(($proc|Measure-Object WorkingSet64 -Sum).Sum/1MB,1) + " MB")
Get-Content $err -ErrorAction SilentlyContinue | Select-String -Pattern "buffer size|kv_|KV " | Select-Object -Last 5 | ForEach-Object { Write-Output ("     " + $_.ToString().Trim()) }