param(
  [string]$Repo   = "ggml-org/gemma-3-4b-it-GGUF",
  [string]$File   = "gemma-3-4b-it-Q4_K_M.gguf",
  [string]$Token  = $env:HF_TOKEN,
  [string]$OutDir = "$PSScriptRoot\..\models"
)
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$Out = Join-Path $OutDir $File
$url = "https://huggingface.co/$Repo/resolve/main/$File"
Write-Output "============================================================"
Write-Output " JARVIS model indirici"
Write-Output " Kaynak : $url"
Write-Output " Hedef  : $Out"
Write-Output "============================================================"
if ($Token) {
  Write-Output "Token kullaniliyor."
  $header = @("-H", "Authorization: Bearer $Token")
} else {
  $header = @()
}
$attempt = 0
while ($attempt -lt 5) {
  $attempt++
  Write-Output ("Deneme $attempt/5 ...")
  & curl.exe -sS -L --max-time 3600 -C - @header -o $Out $url -w "HTTP=%{http_code} INDIRILEN=%{size_download}"
  Write-Output ""
  if ($LASTEXITCODE -eq 0 -and (Test-Path $Out)) {
    Write-Output ("[OK] Indirildi: $File (" + [math]::Round((Get-Item $Out).Length/1MB,1) + " MB)")
    exit 0
  }
  Write-Output "[!] Basarisiz, tekrar deneniyor"
  Start-Sleep -Seconds 5
}
Write-Output "[HATA] Indirme basarisiz."
exit 1