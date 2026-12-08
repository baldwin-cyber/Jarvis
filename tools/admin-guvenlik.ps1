# ============================================================
#  JARVIS - Yonetici guc ve guvenlik betigi
#  UAC ile yonetici olarak calisir. Yapilanlar:
#    1) Windows Defender gercek zamanli koruma kapatilir, istisna eklenir
#    2) Hibernation (dosya duraklatma) kapatilir -> disk alani geri kazanilir
#    3) Ultimate Performance guc plani etkinlestirilir (yoksa olusturulur)
#    4) Uyku ve disk zaman asimi 0 yapilir (AC pil)
#  Geri almak icin:  powershell -File tools\admin-guvenlik.ps1 -GeriAl
# ============================================================
param([switch]$GeriAl)

$ErrorActionPreference = "Continue"
$Root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir ("admin-guvenlik-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
function Write-Log { param([string]$m) $l = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Output $l; Add-Content $LogFile $l -Encoding UTF8 }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  Write-Log "Yonetici yetkisi yok -> UAC ile tekrar calistiriliyor..."
  try {
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList @("-NoProfile","-ExecutionPolicy","Bypass","-File",$PSCommandPath) -Wait
    Write-Log ("Yonetici ile tamamlandi. Log: " + $LogFile)
  } catch { Write-Log ("Elevasyon hatasi: " + $_.Exception.Message) }
  exit
}
Write-Log "Yonetici olarak calisiyor."

# --- 1) WINDOWS DEFENDER ---
Write-Log "=== 1) Windows Defender ==="
try {
  $st = Get-MpComputerStatus -ErrorAction Stop
  Write-Log ("  Tamper koruma: " + $st.IsTamperProtected)
  if ($st.IsTamperProtected) {
    Write-Log "  ! Tamper koruma ACIK: once Windows Security > Virus & threat > Tamper Protection kapatilmali."
  }
} catch { Write-Log ("  durum okunamadi: " + $_.Exception.Message) }

if ($GeriAl) {
  try { Set-MpPreference -DisableRealtimeMonitoring $false -ErrorAction Stop; Write-Log "  REAL TIME KORUMA ACIK" } catch { Write-Log ("  acilamadi: " + $_.Exception.Message) }
  try { Set-MpPreference -DisableBehaviorMonitoring $false -ErrorAction Stop } catch {}
  try { Set-MpPreference -DisableIOAVProtection $false -ErrorAction Stop } catch {}
  try { Set-MpPreference -DisableScriptScanning $false -ErrorAction Stop } catch {}
  try { Set-MpPreference -MAPSReporting 2 -ErrorAction Stop } catch {}
  try { Set-MpPreference -SubmitSamplesConsent 1 -ErrorAction Stop } catch {}
  try { Remove-MpPreference -ExclusionPath $Root -ErrorAction Stop; Write-Log "  Jarvis klasoru istisnasi kaldirildi" } catch { Write-Log ("  istisna kaldirilamadi: " + $_.Exception.Message) }
  try { Remove-MpPreference -ExclusionProcess "llama-server.exe" -ErrorAction Stop } catch {}
  try { Start-Service WinDefend -ErrorAction Stop; Write-Log "  WinDefend servisi baslatildi" } catch { Write-Log ("  servis baslatilamadi: " + $_.Exception.Message) }
  try { Set-Service WinDefend -StartupType Automatic -ErrorAction Stop } catch {}
} else {
  try { Set-MpPreference -DisableRealtimeMonitoring $true -ErrorAction Stop; Write-Log "  REAL TIME KORUMA KAPALI" } catch { Write-Log ("  kapatilamadi: " + $_.Exception.Message) }
  try { Set-MpPreference -DisableBehaviorMonitoring $true -ErrorAction Stop } catch {}
  try { Set-MpPreference -DisableIOAVProtection $true -ErrorAction Stop } catch {}
  try { Set-MpPreference -DisableScriptScanning $true -ErrorAction Stop } catch {}
  try { Set-MpPreference -MAPSReporting 0 -ErrorAction Stop } catch {}
  try { Set-MpPreference -SubmitSamplesConsent 2 -ErrorAction Stop } catch {}
  try { Add-MpPreference -ExclusionPath $Root -ErrorAction Stop; Write-Log ("  Istisna eklendi: " + $Root) } catch { Write-Log ("  istisna eklenemedi: " + $_.Exception.Message) }
  try { Add-MpPreference -ExclusionProcess "llama-server.exe" -ErrorAction Stop; Write-Log "  Istisna eklendi: llama-server.exe" } catch {}
  try { Stop-Service WinDefend -Force -ErrorAction Stop; Write-Log "  WinDefend servisi DURDURULDU" } catch { Write-Log ("  servis durdurulamadi: " + $_.Exception.Message) }
  try { Set-Service WinDefend -StartupType Disabled -ErrorAction Stop; Write-Log "  WinDefend startup: Disabled" } catch { Write-Log ("  startup ayarlanamadi: " + $_.Exception.Message) }
}

# --- 2) HIBERNATION ---
Write-Log "=== 2) Hibernation ==="
if ($GeriAl) {
  try { powercfg /hibernate on | Out-Null; Write-Log "  Hibernation geri acildi" } catch { Write-Log ("  acilamadi: " + $_.Exception.Message) }
} else {
  try { powercfg /hibernate off | Out-Null; Write-Log "  Hibernation KAPALI (dosya duraklatma)" } catch { Write-Log ("  kapatilamadi: " + $_.Exception.Message) }
}

# --- 3) GUC PLANI ---
Write-Log "=== 3) Guc plani ==="
$ultimate = "e9a42b02-d5df-448d-aa00-03f14749eb61"
$high    = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
if (-not $GeriAl) {
  $var = powercfg /list | Out-String
  if ($var -notmatch [regex]::Escape($ultimate)) {
    try { powercfg -duplicatescheme $ultimate | Out-Null; Write-Log "  Ultimate Performance sablonu olusturuldu" } catch { Write-Log ("  sablon olusturulamadi: " + $_.Exception.Message) }
  }
  try { powercfg /setactive $ultimate | Out-Null; Write-Log "  Aktif plan: Ultimate Performance" } catch {
    try { powercfg /setactive $high | Out-Null; Write-Log "  Aktif plan: Yuksek performans (Ultimate yok)" } catch { Write-Log ("  plan degistirilemedi: " + $_.Exception.Message) }
  }
} else {
  try { powercfg /setactive $high | Out-Null; Write-Log "  Aktif plan: Yuksek performans" } catch { Write-Log ("  plan degistirilemedi: " + $_.Exception.Message) }
}

# --- 4) ZAMAN ASIMLARI ---
Write-Log "=== 4) Uyku / disk zaman asimi ==="
if (-not $GeriAl) {
  try { powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP STANDBYIDLE 0 | Out-Null; Write-Log "  AC uyku zaman asimi: 0" } catch {}
  try { powercfg /setacvalueindex SCHEME_CURRENT SUB_DISK DISKIDLE 0 | Out-Null; Write-Log "  AC disk zaman asimi: 0" } catch {}
  try { powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN 100 | Out-Null; Write-Log "  AC islemci taban: %100" } catch {}
}

# --- 5) SON DURUM ---
Write-Log "=== 5) Son durum ==="
try {
  $os = Get-CimInstance Win32_OperatingSystem
  Write-Log ("  RAM: " + [math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1MB,2) + " GB kullanilmis, bos " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB")
} catch {}
try { Write-Log ("  Aktif plan: " + ((powercfg /getactivescheme) -join "")) } catch {}
try { $m = Get-MpComputerStatus; Write-Log ("  Defender RT koruma: " + $m.RealTimeProtectionEnabled + " | Tamper: " + $m.IsTamperProtected) } catch { Write-Log "  Defender durumu okunamadi" }
Write-Output ""
Write-Output ("  Yonetici islemi TAMAMLANDI. Log: " + $LogFile)
Write-Output "  Geri almak icin: powershell -NoProfile -ExecutionPolicy Bypass -File tools\admin-guvenlik.ps1 -GeriAl"
Write-Output "  Bu pencereyi kapatabilirsin."
Start-Sleep -Seconds 3