# Dong goi bo cai BAMBOO Voice thanh 1 file .exe (chay tren Windows, khong can cai them gi)
$ErrorActionPreference = 'Stop'
$B = Split-Path -Parent $MyInvocation.MyCommand.Path
$Ver = '1.0.2'
Start-Transcript -Path (Join-Path $B 'build.log') | Out-Null
try {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (-not (Test-Path $csc)) { $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
    if (-not (Test-Path $csc)) { throw 'Khong tim thay trinh bien dich C# cua .NET Framework 4' }
    $P = Join-Path $B 'payload'
    if (Test-Path $P) { Remove-Item $P -Recurse -Force }
    New-Item -ItemType Directory -Path $P | Out-Null
    Copy-Item (Join-Path $B 'src\*') $P -Recurse -Force
    Get-ChildItem $P -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force

    Write-Host '==> Bien dich trinh khoi dong'
    & $csc /nologo /codepage:65001 /optimize+ /target:winexe "/win32icon:$B\bamboo.ico" "/out:$P\BAMBOO Voice.exe" `
        /r:System.Windows.Forms.dll /r:System.Drawing.dll "$B\Launcher.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Loi bien dich Launcher.cs' }

    Write-Host '==> Nen goi ung dung'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = Join-Path $B 'payload.zip'
    if (Test-Path $zip) { Remove-Item $zip -Force }
    [IO.Compression.ZipFile]::CreateFromDirectory($P, $zip, [IO.Compression.CompressionLevel]::Optimal, $false)

    Write-Host '==> Bien dich bo cai'
    $dist = Join-Path $B 'dist'
    New-Item -ItemType Directory -Force -Path $dist | Out-Null
    $out = Join-Path $dist "BambooVoice-Setup-$Ver.exe"
    Push-Location $B
    & $csc /nologo /codepage:65001 /optimize+ /target:winexe "/win32icon:$B\bamboo.ico" "/out:$out" `
        /resource:payload.zip,payload.zip /r:System.Windows.Forms.dll /r:System.Drawing.dll `
        /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "$B\Setup.cs"
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { throw 'Loi bien dich Setup.cs' }
    # Cap nhat luon trinh khoi dong cho ban dang cai tren may nay (neu co)
    $inst = Join-Path $env:USERPROFILE 'OmniVoice'
    if (Test-Path (Join-Path $inst 'models.ok')) {
        Write-Host '==> Cap nhat trinh khoi dong cho ban cai tren may nay'
        Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq (Join-Path $inst 'OmniVoice Studio.exe') -or $_.Path -eq (Join-Path $inst 'BAMBOO Voice.exe') } | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 800
        Copy-Item "$P\BAMBOO Voice.exe" $inst -Force
        Remove-Item (Join-Path $inst 'OmniVoice Studio.exe') -Force -ErrorAction SilentlyContinue
        $ws = New-Object -ComObject WScript.Shell
        foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
            foreach ($o in @('OmniVoice.lnk', 'OmniVoice Studio.lnk')) { Remove-Item (Join-Path $dir $o) -Force -ErrorAction SilentlyContinue }
            $sc = $ws.CreateShortcut((Join-Path $dir 'BAMBOO Voice.lnk'))
            $sc.TargetPath = Join-Path $inst 'BAMBOO Voice.exe'; $sc.WorkingDirectory = $inst
            $sc.IconLocation = (Join-Path $inst 'BAMBOO Voice.exe') + ',0'; $sc.Description = 'BAMBOO Voice - giong noi AI tieng Viet'; $sc.Save()
        }
        # Ghim tren Taskbar tro vao exe cu -> tro sang exe moi
        $tb = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
        if (Test-Path $tb) { Get-ChildItem $tb -Filter '*.lnk' | ForEach-Object { try { $l = $ws.CreateShortcut($_.FullName); if ($l.TargetPath -like '*OmniVoice Studio.exe') { $l.TargetPath = Join-Path $inst 'BAMBOO Voice.exe'; $l.IconLocation = (Join-Path $inst 'BAMBOO Voice.exe') + ',0'; $l.Save() } } catch {} } }
        # Cap nhat ten trong muc go cai dat (Settings > Apps)
        $uk = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OmniVoiceStudio'
        if (Test-Path $uk) { Set-ItemProperty $uk DisplayName 'BAMBOO Voice'; Set-ItemProperty $uk DisplayVersion $Ver; Set-ItemProperty $uk Publisher 'BAMBOO Voice'; Set-ItemProperty $uk DisplayIcon (Join-Path $inst 'BAMBOO Voice.exe') }
        Start-Process (Join-Path $inst 'BAMBOO Voice.exe') -WorkingDirectory $inst
        Write-Host '    Da tao bieu tuong "BAMBOO Voice" tren Desktop va mo lai ung dung'
    }
    Write-Host ''
    Write-Host "XONG: $out  ($([math]::Round((Get-Item $out).Length / 1KB)) KB)" -ForegroundColor Green
    "OK $out" | Set-Content (Join-Path $B 'build.ok')
} catch {
    Write-Host "LOI: $($_.Exception.Message)" -ForegroundColor Red
    "FAIL $($_.Exception.Message)" | Set-Content (Join-Path $B 'build.ok')
}
Stop-Transcript | Out-Null
