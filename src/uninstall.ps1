# BAMBOO Voice - GO CAI DAT
$ErrorActionPreference = 'Continue'
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$UninstKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OmniVoiceStudio'
$host.UI.RawUI.WindowTitle = 'Go cai dat BAMBOO Voice'

Write-Host '=====================================================' -ForegroundColor Magenta
Write-Host '          GO CAI DAT BAMBOO Voice'                  -ForegroundColor Magenta
Write-Host '=====================================================' -ForegroundColor Magenta
Write-Host "Thu muc: $AppDir"
$a = Read-Host 'Ban chac chan muon go BAMBOO Voice? (c/K)'
if ($a -notmatch '^[cCyY]') { Write-Host 'Da huy.'; Start-Sleep 1; exit 0 }

$k = Read-Host 'Giu lai cac giong da luu (voices), file da tao (outputs) va cai dat? (C/k)'
$keep = ($k -eq '' -or $k -match '^[cCyY]')

Get-Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Id -ne $PID -and $_.Path -and $_.Path.StartsWith($AppDir + '\', [StringComparison]::OrdinalIgnoreCase)
} | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

$desk = [Environment]::GetFolderPath('Desktop'); $progs = [Environment]::GetFolderPath('Programs')
foreach ($l in @('OmniVoice.lnk', 'OmniVoice Studio.lnk', 'BAMBOO Voice.lnk')) {
    Remove-Item (Join-Path $desk $l) -Force -ErrorAction SilentlyContinue
    Remove-Item (Join-Path $progs $l) -Force -ErrorAction SilentlyContinue
}
Remove-Item (Join-Path $progs 'OmniVoice Studio') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $progs 'BAMBOO Voice') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $UninstKey -Recurse -Force -ErrorAction SilentlyContinue

Write-Host 'Dang xoa file (co the mat 1-2 phut)...'
$keepNames = @('voices', 'outputs', 'settings.json', 'tu_dien.json')
Get-ChildItem $AppDir -Force | Where-Object {
    -not ($keep -and ($_.Name -in $keepNames)) -and $_.Name -ne 'uninstall.ps1'
} | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

$cmd = "timeout /t 2 >nul & del /f /q `"$AppDir\uninstall.ps1`" & rmdir `"$AppDir`" 2>nul"
Start-Process cmd.exe -ArgumentList '/c', $cmd -WindowStyle Hidden
Write-Host ''
if ($keep) { Write-Host "Da go BAMBOO Voice. Giong va file am thanh van con trong: $AppDir" -ForegroundColor Green }
else { Write-Host 'Da go hoan toan BAMBOO Voice.' -ForegroundColor Green }
Start-Sleep -Seconds 3
