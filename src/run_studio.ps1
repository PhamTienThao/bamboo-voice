# OmniVoice Studio 2 - khoi dong. -Hidden: chay an (khong hien cua so den), dung cho file "OmniVoice Studio.vbs"
param([switch]$Hidden)
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Port = 8011
$Url = "http://127.0.0.1:$Port"

function Show-Error($msg) {
    if ($Hidden) {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show($msg, 'OmniVoice Studio', 'OK', 'Error') | Out-Null
    } else { Write-Host $msg -ForegroundColor Red; Read-Host 'Nhan Enter de dong' }
}
function Open-AppWindow {
    $cands = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
               "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
    $exe = $cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if ($exe) {
        Start-Process $exe -ArgumentList "--app=$Url", "--user-data-dir=`"$AppDir\webview`"", '--window-size=1440,920', '--disk-cache-size=52428800', '--no-first-run', '--no-default-browser-check'
    } else { Start-Process $Url }
}
function Test-Running { try { (Invoke-WebRequest -UseBasicParsing "$Url/api/ping" -TimeoutSec 2).Content -match 'omnivoice-studio' } catch { $false } }

if (Test-Running) { Open-AppWindow; exit 0 }

$env:HF_HOME = Join-Path $AppDir 'models'
$env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONNOUSERSITE = '1'; $env:PYTHONUNBUFFERED = '1'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$Py = Join-Path $AppDir 'runtime\python.exe'
if (-not (Test-Path $Py)) { $Py = Join-Path $AppDir 'app\.venv\Scripts\python.exe' }
if (-not (Test-Path $Py)) { Show-Error 'Chưa cài đặt môi trường Python. Hãy chạy bộ cài OmniVoice Studio.'; exit 1 }
$logDir = Join-Path $AppDir 'logs'; New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$raw = @((Join-Path $AppDir 'studio\server.py'), '--port', "$Port", '--open', '--data-dir', $AppDir,
         '--model', (Join-Path $AppDir 'models\OmniVoice'), '--asr-model', (Join-Path $AppDir 'models\whisper-large-v3-turbo'),
         '--log-file', (Join-Path $logDir 'studio.log'))
$quoted = $raw | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }

if ($Hidden) {
    $p = Start-Process -FilePath $Py -ArgumentList $quoted -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'console.log') -RedirectStandardError (Join-Path $logDir 'console-err.log')
    # Neu may chu tat ngay trong luc khoi dong -> bao loi
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Milliseconds 500
        if ($p.HasExited) {
            $tail = (Get-Content (Join-Path $logDir 'console-err.log') -Tail 12 -ErrorAction SilentlyContinue) -join "`n"
            Show-Error "OmniVoice Studio không khởi động được.`n`n$tail`n`nXem thêm trong thư mục logs."
            exit 1
        }
        if (Test-Running) { exit 0 }
    }
    exit 0
}
$host.UI.RawUI.WindowTitle = 'OmniVoice Studio (dong cua so nay de tat)'
Write-Host 'Dang khoi dong OmniVoice Studio...' -ForegroundColor Cyan
& $Py @raw
if ($LASTEXITCODE -ne 0) { Show-Error "Lỗi (mã $LASTEXITCODE). Xem logs\studio.log" }
