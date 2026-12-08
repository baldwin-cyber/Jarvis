$ErrorActionPreference = "Continue"
$Root = "C:\Users\WantaBlack\Masaustu_Arsivi\2026-12-08\Jarvis"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir ("admin-cleanup-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
function Write-Log { param([string]$m) $l = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Output $l; Add-Content $LogFile $l -Encoding UTF8 }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
  Write-Log "Yonetici yetkisi yok -> UAC ile tekrar calistiriliyor..."
  try {
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList @("-NoProfile","-ExecutionPolicy","Bypass","-File",$PSCommandPath) -Wait
    Write-Log "Yonetici ile tamamlandi. Detay: $LogFile"
  } catch { Write-Log ("Elevasyon hatasi: " + $_.Exception.Message) }
  exit
}
Write-Log "Yonetici olarak calisiyor."

Write-Log "=== 1) Arka plan servisleri durduruluyor ==="
$svcPlan = @(
  @{Name="DSAService";                      Mode="Disabled"; Note="Intel Driver & Support Assistant - ~125 MB + surekli CPU"},
  @{Name="DSAUpdateService";                Mode="Disabled"; Note="Intel DSA guncelleyici"},
  @{Name="ESRV_SVC_QUEENCREEK";             Mode="Manual";    Note="Intel Energy Server - ~375 MB RAM"},
  @{Name="SystemUsageReportSvc_QUEENCREEK"; Mode="Manual";    Note="Intel SUR telemetri servisi"},
  @{Name="GameLoopService";                 Mode="Disabled"; Note="Tencent GameLoop arka plan servisi"},
  @{Name="spacedeskService";                Mode="Manual";    Note="spacedesk sanal ekran servisi (kullanmazsan kapat)"}
)
foreach ($s in $svcPlan) {
  $svc = Get-Service -Name $s.Name -ErrorAction SilentlyContinue
  if ($svc) {
    if ($svc.Status -eq "Running") { try { Stop-Service -Name $s.Name -Force -ErrorAction Stop; Write-Log ("  DURDURULDU : " + $s.Name) } catch { Write-Log ("  durdurulemedi: " + $s.Name) } }
    try { Set-Service -Name $s.Name -StartupType $s.Mode -ErrorAction Stop; Write-Log ("  AYARLANDI  : " + $s.Name + " -> " + $s.Mode + " (" + $s.Note + ")") } catch { Write-Log ("  ayar yapilamadi: " + $s.Name) }
  } else { Write-Log ("  bulunamadi : " + $s.Name) }
}

Write-Log "=== 2) Planli gorevler devre disi ==="
foreach ($t in @("M2ChillSite24","SSD-Kurulum")) {
  try { Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue } catch {}
  try { Disable-ScheduledTask -TaskName $t -ErrorAction Stop | Out-Null; Write-Log ("  DEVRESI BIRAKILDI: " + $t) } catch { Write-Log ("  devre disi birakilamadi: " + $t) }
}

Write-Log "=== 3) Sayfa dosyasi otomatik yonetime ==="
try {
  $cs = Get-CimInstance Win32_ComputerSystem
  if (-not $cs.AutomaticManagedPagefile) { Set-CimInstance -InputObject $cs -Property @{AutomaticManagedPagefile=$true} -ErrorAction Stop | Out-Null; Write-Log "  Otomatik yonetime gecildi" }
  else { Write-Log "  Zaten otomatik" }
} catch { Write-Log ("  Hata: " + $_.Exception.Message) }

Write-Log "=== 4) Onbellek (standby list) bosaltma ==="
try {
  if (-not ("JarvisMemAdmin" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class JarvisMemAdmin {
  [DllImport("ntdll.dll")]
  public static extern int NtSetSystemInformation(int cls, IntPtr info, int len);
}
"@
  }
  $ptr = [System.Runtime.InteropServices.Marshal]::AllocHGlobal(4)
  [System.Runtime.InteropServices.Marshal]::WriteInt32($ptr, 4)
  $ret = [JarvisMemAdmin]::NtSetSystemInformation(0x50, $ptr, 4)
  [System.Runtime.InteropServices.Marshal]::FreeHGlobal($ptr)
  Write-Log ("  Standby list bosaltildi (kod " + $ret + ")")
} catch { Write-Log ("  Hata: " + $_.Exception.Message) }

Write-Log "=== 5) Son durum ==="
$os = Get-CimInstance Win32_OperatingSystem
Write-Log ("  RAM: " + [math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1MB,2) + " GB kullanilmis, bos " + [math]::Round($os.FreePhysicalMemory/1MB,2) + " GB")
Write-Output ""
Write-Output "  Yonetici temizligi TAMAMLANDI. Log: $LogFile"
Write-Output "  Bu pencereyi kapatabilirsin."
Start-Sleep -Seconds 3