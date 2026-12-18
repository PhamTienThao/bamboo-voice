# BAMBOO Voice - cai dat / cap nhat moi truong chay
# Mac dinh cai vao %USERPROFILE%\OmniVoice. Dung -AppDir de chon thu muc khac.
param(
    [string]$AppDir = (Join-Path $env:USERPROFILE 'OmniVoice'),
    [switch]$NoPause,
    [switch]$NoDesktop
)
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = [IO.Path]::GetFullPath($AppDir).TrimEnd([char]'\', [char]'.')
$SrcDir = Join-Path $AppDir 'app'
$UvDir  = Join-Path $AppDir 'uv'
$Uv     = Join-Path $UvDir 'uv.exe'
$Log    = Join-Path $AppDir 'install.log'

New-Item -ItemType Directory -Force -Path $AppDir, $UvDir | Out-Null
Start-Transcript -Path $Log -Append | Out-Null

# Moi thu (python, cache, model) nam gon trong thu muc OmniVoice
$env:UV_PYTHON_INSTALL_DIR = Join-Path $AppDir 'python'
$env:UV_CACHE_DIR          = Join-Path $AppDir 'cache'
$env:HF_HOME               = Join-Path $AppDir 'models'
$env:UV_HTTP_TIMEOUT       = '600'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$env:PYTHONIOENCODING      = 'utf-8'
$env:PYTHONUNBUFFERED      = '1'
$env:UV_NO_PROGRESS        = '1'
$env:HF_HUB_DISABLE_PROGRESS_BARS = '1'
$env:NO_COLOR              = '1'

function Step($msg) { Write-Host ''; Write-Host "==> $msg" -ForegroundColor Cyan }

# Xoa moi truong .venv: hoac xoa HET, hoac doi ten sang thu muc rac roi bao loi ro rang.
function Remove-VenvFully([string]$Path) {
    if (-not (Test-Path $Path)) { return }
    $trash = "$Path.old-" + (Get-Date -Format 'yyyyMMddHHmmss')
    try {
        # Doi ten truoc (nhanh, nguyen tu) -> thu muc .venv bien mat ngay, khong bao gio con "hong mot nua"
        Rename-Item -Path $Path -NewName (Split-Path $trash -Leaf) -ErrorAction Stop
    } catch {
        throw "Thu muc $Path dang bi khoa (OmniVoice hoac chuong trinh khac dang dung). Hay TAT OmniVoice / KHOI DONG LAI MAY roi chay lai bo cai."
    }
    Remove-Item $trash -Recurse -Force -ErrorAction SilentlyContinue
}

# Chay chuong trinh ngoai (uv, python...) khong mo cua so, in dan ket qua ra log
# va bao "van dang chay" dinh ky de nguoi dung biet may khong bi treo.
function Run-Native([string]$Exe, [string[]]$ArgList, [string]$Label = 'Dang xu ly') {
    $quoted = $ArgList | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }
    $out = [IO.Path]::GetTempFileName(); $err = [IO.Path]::GetTempFileName()
    $p = Start-Process -FilePath $Exe -ArgumentList ($quoted -join ' ') -NoNewWindow -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    $null = $p.Handle
    $pos = @{ $out = 0L; $err = 0L }
    $flush = {
        foreach ($f in @($out, $err)) {
            try {
                $fs = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite')
                $null = $fs.Seek($pos[$f], 'Begin')
                $sr = New-Object IO.StreamReader($fs)
                $txt = $sr.ReadToEnd(); $pos[$f] = $fs.Position; $sr.Close()
                foreach ($l in ($txt -split "`r?`n|`r")) { if ($l.Trim()) { Write-Host "    $l" } }
            } catch {}
        }
    }
    $t0 = Get-Date; $next = 30
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 2
        & $flush
        $sec = ((Get-Date) - $t0).TotalSeconds
        if ($sec -ge $next) {
            Write-Host ("    ... {0} - da {1:N0} phut {2:N0} giay, vui long cho" -f $Label, [math]::Floor($sec / 60), ($sec % 60))
            $next += 30
        }
    }
    $p.WaitForExit(); & $flush
    Remove-Item $out, $err -Force -ErrorAction SilentlyContinue
    $global:LASTEXITCODE = $p.ExitCode
    return $p.ExitCode
}

try {
    # Tat cac tien trinh OmniVoice cu (python.exe...) dang giu file trong thu muc cai
    $old = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Id -ne $PID -and $_.Path -and $_.Path.StartsWith($AppDir, [StringComparison]::OrdinalIgnoreCase) -and
        $_.ProcessName -ne 'OmniVoice Studio' -and $_.ProcessName -ne 'BAMBOO Voice' })
    if ($old.Count -gt 0) {
        Write-Host ("Dang tat {0} tien trinh OmniVoice cu dang chay..." -f $old.Count) -ForegroundColor Yellow
        $old | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
    Step 'Don dep ban OmniVoice cu (giao dien cu)'
    # Tat ban cu dang chay (app_vi.py, cong 8001) o bat ky thu muc nao
    try {
        Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -match 'app_vi\.py' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host '    Da tat ban cu dang chay' }
    } catch {}
    # Cac file khoi dong cu -> chuyen sang mo ban moi (shortcut cu bam vao van ra ban moi)
    $NewExe = Join-Path $AppDir 'BAMBOO Voice.exe'
    # Doi ten OmniVoice Studio -> BAMBOO Voice: bo trinh khoi dong cu
    Remove-Item (Join-Path $AppDir 'OmniVoice Studio.exe') -Force -ErrorAction SilentlyContinue
    $oldDirs = @($AppDir, (Join-Path $env:USERPROFILE 'OmniVoice')) | Select-Object -Unique
    foreach ($od in $oldDirs) {
        if (-not (Test-Path (Join-Path $od 'app_vi.py'))) { continue }
        Set-Content (Join-Path $od 'OmniVoice.bat') ("@echo off`r`nstart `"`" `"$NewExe`"`r`n") -Encoding ASCII
        Set-Content (Join-Path $od 'run.ps1') ("Start-Process `"$NewExe`"`r`n") -Encoding ASCII
        Remove-Item (Join-Path $od 'app_vi.py') -Force -ErrorAction SilentlyContinue
        foreach ($junk in @('tao_goi_offline.ps1', 'Tao-Goi-Cai-Offline.bat', 'offline-kit', 'Uninstall.exe')) {
            Remove-Item (Join-Path $od $junk) -Recurse -Force -ErrorAction SilentlyContinue
        }
        Get-ChildItem $od -Filter 'OmniVoiceStudio-Setup-1.*.exe' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
        Write-Host "    Da chuyen ban cu o $od sang ban moi"
    }
    # Muc go cai dat cua bo cai cu (Uninstall.exe) -> bo di de khong go nham ban moi
    try {
        Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | ForEach-Object {
            $pp = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
            if ($pp.DisplayName -like 'OmniVoice*' -and "$($pp.UninstallString)" -match 'Uninstall\.exe') { Remove-Item $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue }
        }
    } catch {}
    # Ban cu nam o thu muc khac -> chep lai model va giong da luu (khoi tai lai ~5 GB)
    $oldHome = Join-Path $env:USERPROFILE 'OmniVoice'
    if (($oldHome -ne $AppDir) -and (Test-Path (Join-Path $oldHome 'models.ok')) -and -not (Test-Path (Join-Path $AppDir 'models.ok'))) {
        Write-Host "    Tim thay ban cu o $oldHome -> chep model va giong sang thu muc moi..."
        $null = Run-Native 'robocopy.exe' @((Join-Path $oldHome 'models'), (Join-Path $AppDir 'models'), '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP') 'Dang chep model'
        if (Test-Path (Join-Path $oldHome 'voices')) {
            $null = Run-Native 'robocopy.exe' @((Join-Path $oldHome 'voices'), (Join-Path $AppDir 'voices'), '/E', '/XC', '/XN', '/XO', '/NFL', '/NDL', '/NJH', '/NJS', '/NP') 'Dang chep giong'
        }
    }

    Step 'Kiem tra GPU'
    $gpus = @()
    try { $gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion) } catch {}
    foreach ($g in $gpus) { Write-Host ("  - {0}  (driver {1})" -f $g.Name, $g.DriverVersion) }
    $nvCard = $gpus | Where-Object { $_.Name -match 'NVIDIA' } | Select-Object -First 1
    $nv = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $nv -and (Test-Path "$env:SystemRoot\System32\nvidia-smi.exe")) { $nv = "$env:SystemRoot\System32\nvidia-smi.exe" }
    if ($nv) {
        $null = Run-Native "$nv" @('--query-gpu=name,memory.total,driver_version', '--format=csv,noheader') 'Kiem tra GPU'
    } elseif ($nvCard) {
        Write-Host "Tim thay $($nvCard.Name) nhung driver NVIDIA chua day du." -ForegroundColor Yellow
        Write-Host 'Nen cai/cap nhat driver moi nhat tai https://www.nvidia.com/Download/index.aspx de app chay bang GPU.' -ForegroundColor Yellow
    } else {
        Write-Host 'Khong thay card NVIDIA -> OmniVoice se chay bang CPU (cham hon).' -ForegroundColor Yellow
    }

    Step '[1/5] Tai uv (trinh quan ly Python)'
    if (-not (Test-Path $Uv)) {
        $zip = Join-Path $env:TEMP 'uv-omnivoice.zip'
        $tmp = Join-Path $env:TEMP 'uv-omnivoice'
        Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
        Expand-Archive $zip -DestinationPath $tmp -Force
        Get-ChildItem $tmp -Recurse -Include 'uv.exe','uvx.exe','uvw.exe' | Copy-Item -Destination $UvDir -Force
        Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
    $null = Run-Native $Uv @('--version')

    Step '[2/5] Tai ma nguon OmniVoice tu GitHub'
    $zip = Join-Path $env:TEMP 'omnivoice-src.zip'
    $tmp = Join-Path $env:TEMP 'omnivoice-src'
    # Uu tien ban da kiem thu (v0.2.1), neu khong co thi lay ban moi nhat
    try {
        Invoke-WebRequest -UseBasicParsing 'https://github.com/k2-fsa/OmniVoice/archive/refs/tags/v0.2.1.zip' -OutFile $zip
        Write-Host '    Dung OmniVoice v0.2.1'
    } catch {
        Invoke-WebRequest -UseBasicParsing 'https://github.com/k2-fsa/OmniVoice/archive/refs/heads/master.zip' -OutFile $zip
        Write-Host '    Dung OmniVoice ban moi nhat (master)'
    }
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive $zip -DestinationPath $tmp -Force
    $inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
    if (Test-Path $SrcDir) {
        # giu lai .venv de cap nhat nhanh hon
        Get-ChildItem $SrcDir -Force | Where-Object { $_.Name -ne '.venv' } | Remove-Item -Recurse -Force
    } else {
        New-Item -ItemType Directory -Force -Path $SrcDir | Out-Null
    }
    Copy-Item (Join-Path $inner.FullName '*') $SrcDir -Recurse -Force
    Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue

    Step '[3/5] Cai Python 3.11 + PyTorch (CUDA 12.8) + thu vien  (~3-5 GB, co the mat 10-30 phut)'
    $Venv = Join-Path $SrcDir '.venv'
    Get-ChildItem $SrcDir -Directory -Filter '.venv.old-*' -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    if ((Test-Path $Venv) -and -not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) {
        Write-Host 'Phat hien moi truong Python cu bi hong -> xoa va cai lai.' -ForegroundColor Yellow
        Remove-VenvFully $Venv
    }
    Push-Location $SrcDir
    # Kiem tra THAT SU nap duoc thu vien. Hong (thieu file) -> xoa han .venv va tao lai tu cache.
    $syncArgs = @('sync', '--python', '3.11')
    $VenvPy = Join-Path $Venv 'Scripts\python.exe'
    if (Test-Path $VenvPy) {
        $chk = Run-Native $VenvPy @('-c', 'import torch, torchaudio, transformers, soundfile, librosa, starlette, uvicorn, multipart, omnivoice') 'Kiem tra thu vien'
        if ($chk -ne 0) {
            Write-Host 'Moi truong Python bi hong (thieu file) -> xoa va tao lai (dung lai file da tai, khong mat nhieu thoi gian).' -ForegroundColor Yellow
            Remove-VenvFully $Venv
        }
    }
    $null = Run-Native $Uv $syncArgs 'Dang tai va cai Python + PyTorch'
    if ($LASTEXITCODE -ne 0) {
        # Python tai ve bi hong (thieu file) -> xoa sach va tai lai
        Write-Host 'Ban Python tai truoc do bi loi -> xoa va tai lai Python 3.11...' -ForegroundColor Yellow
        Remove-VenvFully $Venv
        Remove-Item $env:UV_PYTHON_INSTALL_DIR -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path $env:UV_PYTHON_INSTALL_DIR) {
            # Van bi khoa -> cai Python vao thu muc moi, bo qua thu muc cu
            $env:UV_PYTHON_INSTALL_DIR = Join-Path $AppDir ('python-' + (Get-Date -Format 'yyyyMMddHHmmss'))
            Write-Host "Thu muc Python cu dang bi khoa -> cai vao $($env:UV_PYTHON_INSTALL_DIR)" -ForegroundColor Yellow
        }
        $null = Run-Native $Uv @('python', 'install', '3.11') 'Dang tai Python 3.11'
        $null = Run-Native $Uv @('sync', '--python', '3.11') 'Dang tai va cai Python + PyTorch'
    }
    if ($LASTEXITCODE -ne 0) {
        # Van loi -> dung Python co san tren may (>= 3.10)
        Write-Host 'Khong cai duoc Python 3.11 rieng -> thu dung Python co san tren may...' -ForegroundColor Yellow
        Remove-VenvFully $Venv
        $null = Run-Native $Uv @('sync', '--python-preference', 'only-system') 'Dang cai thu vien'
    }
    if ($LASTEXITCODE -ne 0) {
        throw 'Khong cai duoc moi truong Python. Hay KHOI DONG LAI MAY (de giai phong file dang bi khoa) roi chay lai bo cai. Neu van loi, tam tat phan mem diet virus.'
    }
    $Py = Join-Path $SrcDir '.venv\Scripts\python.exe'
    if (-not (Test-Path $Py)) { throw 'Khong tao duoc moi truong Python (.venv)' }
    # Thu vien cho giao dien OmniVoice Studio (thuong da co san)
    $webOk = ((Run-Native $Py @('-c', 'import starlette, uvicorn, multipart, soundfile') 'Kiem tra thu vien giao dien') -eq 0)
    if (-not $webOk) {
        $null = Run-Native $Uv @('pip', 'install', '--python', $Py, 'starlette', 'uvicorn', 'python-multipart', 'soundfile') 'Cai thu vien giao dien'
    }
    # Thu vien loc on HarmoChrono (khong bat buoc - thieu thi ung dung tu cai khi dung lan dau)
    $hcOk = ((Run-Native $Py @('-c', 'import onnxruntime, harmochrono, einops, rotary_embedding_torch') 'Kiem tra thu vien loc on') -eq 0)
    if (-not $hcOk) {
        $null = Run-Native $Uv @('pip', 'install', '--python', $Py, 'onnxruntime>=1.18.0', 'harmochrono>=1.0.0', 'einops>=0.6', 'rotary-embedding-torch==0.8.3') 'Cai thu vien loc on (HarmoChrono, MossFormer2)'
    }
    $null = Run-Native $Py @('-c', "import torch; print('PyTorch', torch.__version__, '- GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'khong (CPU)')") 'Kiem tra PyTorch'
    $cudaOk = ((Run-Native $Py @('-c', 'import sys, torch; sys.exit(0 if torch.cuda.is_available() else 3)') 'Kiem tra GPU') -eq 0)
    if ($cudaOk) {
        Write-Host 'GPU NVIDIA hoat dong tot - OmniVoice se chay bang GPU.' -ForegroundColor Green
    } elseif ($nvCard) {
        Write-Host "CANH BAO: may co $($nvCard.Name) nhung PyTorch chua dung duoc GPU." -ForegroundColor Yellow
        Write-Host 'Hay cap nhat driver NVIDIA (ban 570 tro len), khoi dong lai may, roi mo app. Khong can cai lai.' -ForegroundColor Yellow
    }
    Pop-Location

    Step '[4/5] Tai model OmniVoice + Whisper (de tu dong nhan dang loi giong mau)'
    Remove-Item (Join-Path $AppDir 'models.ok') -Force -ErrorAction SilentlyContinue
    Push-Location $SrcDir
    $null = Run-Native $Py @((Join-Path $Here 'download_models.py'), $AppDir) 'Dang tai model (~4-5 GB)'
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Chua tai duoc model - app se tu tai o lan chay dau tien.' -ForegroundColor Yellow
    }
    Pop-Location

    # Ban cu o thu muc khac da duoc thay the -> xoa phan nang cua ban cu (giu lai giong + file da tao)
    if (($oldHome -ne $AppDir) -and (Test-Path (Join-Path $oldHome 'models.ok')) -and (Test-Path (Join-Path $AppDir 'models.ok'))) {
        Write-Host "    Xoa thu vien/model cua ban cu o $oldHome de giai phong o dia (giu lai voices, outputs)..."
        foreach ($sub in @('app', 'python', 'cache', 'models', 'uv', 'offline-kit')) {
            Remove-Item (Join-Path $oldHome $sub) -Recurse -Force -ErrorAction SilentlyContinue
        }
        Remove-Item (Join-Path $oldHome 'models.ok') -Force -ErrorAction SilentlyContinue
    }

    # Don bo nho tam cua lan cai (thu vien da cai xong, khong can giu ban sao ~3-5 GB)
    if ($cudaOk -or (Test-Path $Py)) {
        Write-Host '    Don bo nho tam cai dat de tiet kiem o dia...'
        $null = Run-Native $Uv @('cache', 'clean') 'Don bo nho tam'
        Get-ChildItem $AppDir -Filter 'OmniVoiceStudio-Setup-1.*.exe' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    }

    Step '[5/5] Tao shortcut'
    $ws   = New-Object -ComObject WScript.Shell
    $desk = [Environment]::GetFolderPath('Desktop')
    $progs = [Environment]::GetFolderPath('Programs')
    # Bo shortcut cua ban cu (giao dien Gradio)
    foreach ($old in @((Join-Path $desk 'OmniVoice.lnk'), (Join-Path $progs 'OmniVoice.lnk'), (Join-Path $desk 'OmniVoice Studio.lnk'), (Join-Path $progs 'OmniVoice Studio.lnk'))) {
        Remove-Item $old -Force -ErrorAction SilentlyContinue
    }
    # Moi shortcut cu tro vao ban cu (OmniVoice.bat / run.ps1 / app_vi / cong 8001) -> tro sang ban moi
    $lnkDirs = @($desk, $progs, [Environment]::GetFolderPath('StartMenu'), [Environment]::GetFolderPath('CommonDesktopDirectory'),
                 [Environment]::GetFolderPath('CommonPrograms'), (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'))
    foreach ($d in ($lnkDirs | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique)) {
        Get-ChildItem $d -Filter '*.lnk' -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
            try {
                $l = $ws.CreateShortcut($_.FullName)
                $t = "$($l.TargetPath) $($l.Arguments)"
                if ($t -match 'OmniVoice' -and $t -match 'OmniVoice\.bat|run\.ps1|app_vi|127\.0\.0\.1:8001|OmniVoice Studio\.exe') {
                    $l.TargetPath = $NewExe; $l.Arguments = ''; $l.WorkingDirectory = $AppDir; $l.IconLocation = "$NewExe,0"
                    $l.Save()
                    Write-Host "    Da chuyen shortcut cu sang ban moi: $($_.FullName)"
                }
            } catch {}
        }
    }
    $targets = @((Join-Path $progs 'BAMBOO Voice.lnk'))
    if (-not $NoDesktop) { $targets += (Join-Path $desk 'BAMBOO Voice.lnk') }
    foreach ($t in $targets) {
        $s = $ws.CreateShortcut($t)
        $s.TargetPath       = Join-Path $AppDir 'BAMBOO Voice.exe'
        $s.WorkingDirectory = $AppDir
        $s.IconLocation     = (Join-Path $AppDir 'BAMBOO Voice.exe') + ',0'
        $s.Description      = 'BAMBOO Voice - giong noi AI tieng Viet'
        $s.Save()
    }

    Write-Host ''
    Write-Host '==================================================' -ForegroundColor Green
    Write-Host ' CAI DAT XONG!  Mo app bang shortcut "BAMBOO Voice"'   -ForegroundColor Green
    Write-Host ' tren Desktop hoac Start Menu.'                     -ForegroundColor Green
    Write-Host " Thu muc cai: $AppDir"                              -ForegroundColor Green
    Write-Host '==================================================' -ForegroundColor Green
    Stop-Transcript | Out-Null
    exit 0
}
catch {
    Write-Host ''
    Write-Host "LOI: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Xem chi tiet trong: $Log" -ForegroundColor Red
    Stop-Transcript | Out-Null
    exit 1
}
