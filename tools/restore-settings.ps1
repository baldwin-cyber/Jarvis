$ErrorActionPreference = "Continue"
$Root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir ("restore-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
function Write-Log { param([string]$m) $l = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Output $l; Add-Content $LogFile $l }

Write-Log "=== Sistem ayarlari geri yukleniyor ==="
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Log ("Yonetici yetkisi = " + $isAdmin + "  (servis ayarlari icin yonetici gerekir)")

try { powercfg.exe /setactive 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c | Out-Null; Write-Log "Guc plani: Yuksek Performans geri alindi" } catch { Write-Log ("Hata: " + $_.Exception.Message) }

$svcPlan = @(
  @{Name="DSAService"; Mode="Automatic"},
  @{Name="DSAUpdateService"; Mode="Automatic"},
  @{Name="ESRV_SVC_QUEENCREEK"; Mode="Automatic"},
  @{Name="SystemUsageReportSvc_QUEENCREEK"; Mode="Automatic"},
  @{Name="GameLoopService"; Mode="Automatic"},
  @{Name="spacedeskService"; Mode="Automatic"}
)
foreach ($s in $svcPlan) {
  try { Set-Service -Name $s.Name -StartupType $s.Mode -ErrorAction Stop; Write-Log ("Servis geri alindi: " + $s.Name + " -> " + $s.Mode) }
  catch { Write-Log ("Geri alinamadi (" + $s.Name + "): " + $_.Exception.Message) }
}

foreach ($t in @("PenguageServer","PenguageGenerator","PenguageTunnel","M2ChillSite24","SSD-Kurulum")) {
  try { Enable-ScheduledTask -TaskName $t -ErrorAction Stop | Out-Null; Write-Log ("Gorev etkinlestirildi: " + $t) }
  catch { Write-Log ("Gorev etkinlestirilemedi (" + $t + "): " + $_.Exception.Message) }
}

$bak = Join-Path $Root "tools\backup\M2Chill-Servis.cmd.disabled"
$startup = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\M2Chill-Servis.cmd"
if (Test-Path $bak) {
  try { Move-Item -Path $bak -Destination $startup -Force -ErrorAction Stop; Write-Log "M2Chill-Servis.cmd Startup klasorune geri konuldu" } catch { Write-Log ("Hata: " + $_.Exception.Message) }
}

$ssd = "C:\Users\WantaBlack\.minimax\sessions\mvs_fa95d096e6cd4448bbf12b7b1ba6f4fd\workspace\ssd-setup.ps1"
$ssdDis = "C:\Users\WantaBlack\.minimax\sessions\mvs_fa95d096e6cd4448bbf12b7b1ba6f4fd\workspace\ssd-setup.ps1.disabled"
if (Test-Path $ssdDis) {
  try { Rename-Item -Path $ssdDis -NewName "ssd-setup.ps1" -Force -ErrorAction Stop; Write-Log "ssd-setup.ps1 geri adlandirildi" } catch { Write-Log ("Hata: " + $_.Exception.Message) }
}

try { New-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR" -Name "AppCaptureEnabled" -Value 1 -PropertyType DWord -Force | Out-Null; Write-Log "GameDVR geri acildi" } catch {}
Write-Log ("Log: " + $LogFile)
