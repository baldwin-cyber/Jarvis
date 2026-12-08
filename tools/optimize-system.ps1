$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"

$Root    = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$LogDir  = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir ("optimize-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")

function Write-Log {
  param([string]$Message)
  $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Message
  Write-Output $line
  Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Log ("Yonetici yetkisi = " + $isAdmin)

$os0 = Get-CimInstance Win32_OperatingSystem
Write-Log ("BASLANGIC RAM: " + [math]::Round(($os0.TotalVisibleMemorySize - $os0.FreePhysicalMemory)/1MB,2) + " GB kullanilmis / " + [math]::Round($os0.TotalVisibleMemorySize/1MB,2) + " GB")

Write-Log "=== 1) Guc plani: Yuksek Performans -> Dengeli ==="
try {
  powercfg.exe /setactive SCHEME_BALANCED | Out-Null
  Write-Log "  Aktif plan degistirildi: DENGELI (Balanced)"
} catch { Write-Log ("  Hata: " + $_.Exception.Message) }

Write-Log "=== 2) Arka plan servisleri ==="
$svcPlan = @(
  @{Name="DSAService";                      Mode="Disabled"; Note="Intel Driver & Support Assistant - surekli CPU tarar"},
  @{Name="DSAUpdateService";                Mode="Disabled"; Note="Intel DSA guncelleyici servisi"},
  @{Name="ESRV_SVC_QUEENCREEK";             Mode="Manual";    Note="Intel Energy Server - ~375 MB RAM"},
  @{Name="SystemUsageReportSvc_QUEENCREEK"; Mode="Manual";    Note="Intel SUR kullanim/telemetri servisi"},
  @{Name="GameLoopService";                 Mode="Disabled"; Note="Tencent GameLoop arka plan servisi"},
  @{Name="spacedeskService";                Mode="Manual";    Note="spacedesk sanal ekran servisi"},
  @{Name="SysMain";                         Mode="Disabled"; Note="Windows Superfetch / onbellek"},
  @{Name="WSearch";                         Mode="Disabled"; Note="Windows Search indeksi"}
)
foreach ($s in $svcPlan) {
  $svc = Get-Service -Name $s.Name -ErrorAction SilentlyContinue
  if ($svc) {
    if ($svc.Status -eq "Running") {
      try { Stop-Service -Name $s.Name -Force -ErrorAction Stop; Write-Log ("  DURDURULDU  : " + $s.Name) }
      catch { Write-Log ("  durdurulemedi: " + $s.Name + " -> " + $_.Exception.Message) }
    }
    try { Set-Service -Name $s.Name -StartupType $s.Mode -ErrorAction Stop; Write-Log ("  AYARLANDI   : " + $s.Name + " -> " + $s.Mode + " (" + $s.Note + ")") }
    catch { Write-Log ("  ayar yapilamadi: " + $s.Name + " -> " + $_.Exception.Message) }
  } else { Write-Log ("  bulunamadi: " + $s.Name) }
}

Write-Log "=== 3) Baslangic (Startup) ogeleri ==="
function Disable-StartupEntry {
  param([string]$RunKeyPath, [string]$ValueName, [string]$ApprovedPath)
  $rk = Get-Item $RunKeyPath -ErrorAction SilentlyContinue
  if ($rk -and ($rk.GetValueNames() -contains $ValueName)) {
    try { Remove-ItemProperty -Path $RunKeyPath -Name $ValueName -ErrorAction Stop } catch { Write-Log ("  Run degeri silinemedi: " + $_.Exception.Message) }
  }
  try {
    $ak = Get-Item $ApprovedPath -ErrorAction SilentlyContinue
    if (-not $ak) { New-Item -Path $ApprovedPath -Force | Out-Null }
    $bytes = [byte[]](3,0,0,0,0,0,0,0,0,0,0,0)
    New-ItemProperty -Path $ApprovedPath -Name $ValueName -Value $bytes -PropertyType Binary -Force | Out-Null
    Write-Log ("  KAPATILDI   : " + $ValueName)
  } catch { Write-Log ("  StartupApproved yazilamadi (" + $ValueName + "): " + $_.Exception.Message) }
}
Disable-StartupEntry -RunKeyPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -ValueName "MicrosoftEdgeAutoLaunch_F2D9EF37335B4F0FA256515BC22689A0" -ApprovedPath "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
Disable-StartupEntry -RunKeyPath "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -ValueName "OneDrive" -ApprovedPath "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

Write-Log "=== 4) Onbellek (standby list) bosaltma ==="
try {
  if (-not ("JarvisMem" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class JarvisMem {
  [DllImport("ntdll.dll")]
  public static extern int NtSetSystemInformation(int cls, IntPtr info, int len);
}
"@
  }
  $ptr = [System.Runtime.InteropServices.Marshal]::AllocHGlobal(4)
  [System.Runtime.InteropServices.Marshal]::WriteInt32($ptr, 4)
  $ret = [JarvisMem]::NtSetSystemInformation(0x50, $ptr, 4)
  [System.Runtime.InteropServices.Marshal]::FreeHGlobal($ptr)
  Write-Log ("  Standby list bosaltildi, donus kodu = " + $ret)
} catch { Write-Log ("  Hata: " + $_.Exception.Message) }

Write-Log "=== 5) Gecici dosya / hata raporu temizligi ==="
$delCount = 0
$targets = @($env:TEMP, "C:\Windows\Temp")
foreach ($t in $targets) {
  $items = Get-ChildItem -Path $t -Force -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-1) }
  $delCount += ($items | Measure-Object).Count
  $items | Remove-Item -Force -Recurse -ErrorAction SilentlyContinue
}
Remove-Item "$env:LOCALAPPDATA\Microsoft\Windows\WER\*" -Recurse -Force -ErrorAction SilentlyContinue
Write-Log ("  ~" + $delCount + " eski gecici dosya temizlendi")

Write-Log "=== 6) Sayfa dosyasi: sistem tarafindan yonetilen ==="
try {
  $cs = Get-CimInstance Win32_ComputerSystem
  if ($cs.AutomaticManagedPagefile) {
    Write-Log "  Zaten otomatik yonetiliyor"
  } else {
    Set-CimInstance -InputObject $cs -Property @{AutomaticManagedPagefile=$true} -ErrorAction Stop | Out-Null
    Write-Log "  Otomatik yonetime gecildi (yeniden baslatma sonrasi tam etki)"
  }
} catch { Write-Log ("  Hata (yonetici gerekir): " + $_.Exception.Message) }

Write-Log "=== 7) Oncelik ayarlari (AlestaMT2 KORUNUYOR) ==="
Get-Process -Name "AlestaMT2" -ErrorAction SilentlyContinue | ForEach-Object {
  try { $_.PriorityClass = "AboveNormal"; Write-Log ("  AlestaMT2 (" + $_.Id + ") -> Yuksek Normal (performans icin yukseltildi)") } catch {}
}
foreach ($n in @("chrome","msedge","esrv","esrv_svc","DSAService","DSAUpdateService","GameLoopService")) {
  Get-Process -Name $n -ErrorAction SilentlyContinue | ForEach-Object { try { $_.PriorityClass = "BelowNormal" } catch {} }
}
Write-Log "  Arka plan uygulamalari BelowNormal yapildi"

Write-Log "=== 8) GameDVR / oyun kaydi arka plan yukunu azalt ==="
try {
  New-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR" -Name "AppCaptureEnabled" -Value 0 -PropertyType DWord -Force | Out-Null
  New-ItemProperty -Path "HKCU:\System\GameConfigStore" -Name "GameDVR_Enabled" -Value 0 -PropertyType DWord -Force | Out-Null
  Write-Log "  GameDVR kapatildi"
} catch { Write-Log ("  Hata: " + $_.Exception.Message) }

Start-Sleep -Seconds 2
$os1 = Get-CimInstance Win32_OperatingSystem
Write-Log ("BITIS RAM: " + [math]::Round(($os1.TotalVisibleMemorySize - $os1.FreePhysicalMemory)/1MB,2) + " GB kullanilmis / " + [math]::Round($os1.TotalVisibleMemorySize/1MB,2) + " GB")
Write-Log ("Bos RAM: " + [math]::Round($os1.FreePhysicalMemory/1MB,2) + " GB")
Write-Log ("Log: " + $LogFile)
