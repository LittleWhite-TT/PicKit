# Copy the build to %LOCALAPPDATA%\Programs\PicKit and create shortcuts.
param(
    [string]$Target = (Join-Path $env:LOCALAPPDATA 'Programs\PicKit')
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$source = Join-Path $root 'dist\PicKit'
if (-not (Test-Path (Join-Path $source 'PicKit.exe'))) {
    throw "dist\PicKit\PicKit.exe not found. Run .\build.ps1 first."
}

if (Get-Process PicKit -ErrorAction SilentlyContinue) {
    Write-Host "Closing running PicKit..."
    Get-Process PicKit | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

New-Item -ItemType Directory -Force -Path $Target | Out-Null
Copy-Item (Join-Path $source '*') $Target -Recurse -Force

$exe = Join-Path $Target 'PicKit.exe'
$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'PicKit'
New-Item -ItemType Directory -Force -Path $startMenu | Out-Null

foreach ($link in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'PicKit.lnk'),
                    (Join-Path $startMenu 'PicKit.lnk'))) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $Target
    $shortcut.IconLocation = $exe
    $shortcut.Description = 'PicKit - batch image toolkit'
    $shortcut.Save()
    Write-Host "Shortcut: $link"
}

Write-Host "Installed to: $Target"
Write-Host "If autostart was enabled before, open Settings and toggle it once to point at the new path."
