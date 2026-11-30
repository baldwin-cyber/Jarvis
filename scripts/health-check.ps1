$ErrorActionPreference = "Continue"
$Port = if ($env:JARVIS_PORT) { $env:JARVIS_PORT } else { "8080" }
$Url  = "http://127.0.0.1:$Port"

Write-Output "=== JARVIS saglik kontrolu ==="
$proc = Get-Process -Name "llama-server" -ErrorAction SilentlyContinue
if ($proc) { Write-Output ("  Surec    : PID " + ($proc.Id -join ", ") + "  |  RAM " + [math]::Round(($proc | Measure-Object WorkingSet64 -Sum).Sum/1MB,1) + " MB") }
else { Write-Output "  Surec    : CALISMIYOR" }

try { $m = Invoke-RestMethod -Uri "$Url/v1/models" -TimeoutSec 10; Write-Output ("  API      : AYAKTA -> " + (Split-Path $m.data[0].id -Leaf)) }
catch { Write-Output ("  API      : YANIT YOK (" + $_.Exception.Message + ")"); exit 1 }

Write-Output "=== Uretim hiz testi (gercek token/sn) ==="
$body = @{
  model = "local"
  messages = @(@{role="user"; content="Turkce, 3 cumleyle kahve nedir anlat."})
  max_tokens = 80
  timings_per_token = $true
} | ConvertTo-Json -Depth 6
$sw = [Diagnostics.Stopwatch]::StartNew()
$r = Invoke-RestMethod -Uri "$Url/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 900
$sw.Stop()
Write-Output ("  Cevap    : " + ($r.choices[0].message.content -replace "\s+"," "))
Write-Output ("  Toplam   : " + [math]::Round($sw.Elapsed.TotalSeconds,2) + " sn")
if ($r.timings) {
  Write-Output ("  Prompt   : " + $r.timings.prompt_n + " token / " + [math]::Round($r.timings.prompt_ms/1000,2) + " sn (" + [math]::Round($r.timings.prompt_per_second,2) + " tok/sn)")
  Write-Output ("  Uretim   : " + $r.timings.predicted_n + " token / " + [math]::Round($r.timings.predicted_ms/1000,2) + " sn (" + [math]::Round($r.timings.predicted_per_second,2) + " tok/sn)")
} else {
  Write-Output ("  Genel    : " + $r.usage.completion_tokens + " token / " + [math]::Round($sw.Elapsed.TotalSeconds,2) + " sn")
}

$os = Get-CimInstance Win32_OperatingSystem
Write-Output ("  Sistem   : RAM " + [math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1MB,2) + " GB kullanilmis, " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB bos")
Write-Output ""