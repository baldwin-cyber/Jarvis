$ErrorActionPreference = "Continue"
$Root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "tools\backup") | Out-Null
$LogFile = Join-Path $LogDir ("stop-background-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
function Write-Log {
  param([string]$Message)
  $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Message
  Write-Output $line
  Add-Content -Path $LogFile -Value $line -Encoding UTF8
}
Write-Log "=== 1) Penguage / Language-server / M2Chill surecleri durduruluyor ==="

$patterns = @("Language-server","LanguageApp","mt2ChillWanta","M2Chill-KeyServer","M2Chill-Site","tunnel_manager","run_generator","run_server.ps1","watchdog.py","server\server.py")
$all = Get-CimInstance Win32_Process
$targets = @()
foreach ($p in $all) {
  if ($p.Name -match "^(AlestaMT2|MiniMax Code|MiniMaxCode)\.exe$") { continue }
  if ($p.Name -match "^(M2Chill-KeyServer|M2Chill-Site)\.exe$") { $targets += $p; continue }
  $cl = $p.CommandLine
  if (-not $cl) { continue }
  foreach ($pat in $patterns) {
    if ($cl -like ("*" + $pat + "*")) { $targets += $p; break }
  }
}
$targets = $targets | Sort-Object ProcessId -Unique
foreach ($p in $targets) {
  try {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
    Write-Log ("  KILL PID " + $p.ProcessId + " : " + $p.Name)
  } catch { Write-Log ("  kill edilemedi PID " + $p.ProcessId + " (" + $p.Name + "): " + $_.Exception.Message) }
}
Start-Sleep -Seconds 3

Write-Log "=== 2) Eski MCode oturumundan kalan cloudflared tuneli + adb ==="
foreach ($n in @("cloudflared","adb")) {
  Get-CimInstance Win32_Process | Where-Object { $_.Name -eq ($n + ".exe") } | ForEach-Object {
    if ($_.CommandLine -match "mvs_951ae0eb991c401ea91cd79ced2d07f6" -or $n -eq "adb") {
      try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop; Write-Log ("  KILL PID " + $_.ProcessId + " : " + $_.Name) } catch { Write-Log ("  kill edilemedi: " + $_.Name) }
    }
  }
}

Write-Log "=== 3) Planli gorevler devre disi ==="
foreach ($t in @("PenguageServer","PenguageGenerator","PenguageTunnel","M2ChillSite24","SSD-Kurulum")) {
  $task = Get-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue
  if ($task) {
    try { Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue } catch {}
    try { Disable-ScheduledTask -TaskName $t -ErrorAction Stop | Out-Null; Write-Log ("  DEVRESI BIRAKILDI: " + $t) }
    catch { Write-Log ("  devre disi birakilamadi: " + $t + " -> " + $_.Exception.Message) }
  } else { Write-Log ("  bulunamadi: " + $t) }
}

Write-Log "=== 4) Startup klasorundeki M2Chill-Servis.cmd kaldiriliyor ==="
$startup = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\M2Chill-Servis.cmd"
if (Test-Path $startup) {
  $bak = Join-Path $Root "tools\backup\M2Chill-Servis.cmd.disabled"
  try { Move-Item -Path $startup -Destination $bak -Force -ErrorAction Stop; Write-Log ("  Yedeklendi ve kaldirildi: " + $bak) }
  catch { Write-Log ("  Hata: " + $_.Exception.Message) }
} else { Write-Log ("  bulunamadi (zaten kaldirilmis)") }

Write-Log "=== 5) Kalan M2Chill/Penguage surec kontrolu ==="
$rem = Get-CimInstance Win32_Process | Where-Object { $_.Name -match "M2Chill|Penguage" -or ($_.CommandLine -and ($_.CommandLine -like "*Language-server*" -or $_.CommandLine -like "*mt2ChillWanta*")) }
if ($rem) { foreach ($r in $rem) { Write-Log ("  KALAN: PID " + $r.ProcessId + " " + $r.Name) } } else { Write-Log "  Temiz - hicbir Penguage/M2Chill surucu kalmadi" }

Write-Log "=== 6) AlestaMT2 kontrolu (DOKUNULMADI) ==="
Get-Process -Name "AlestaMT2" -ErrorAction SilentlyContinue | ForEach-Object { Write-Log ("  Ayakta: PID " + $_.Id + " Oncelik=" + $_.PriorityClass + " WS=" + [math]::Round($_.WorkingSet64/1MB,1) + "MB") }

Start-Sleep -Seconds 2
$os = Get-CimInstance Win32_OperatingSystem
Write-Log ("RAM: " + [math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory)/1MB,2) + " GB kullanilmis, bos " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB")
Write-Log ("Log: " + $LogFile)
