# Rebuild dist\PicKit from source.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$env:PYTHONPATH = Join-Path $root 'vendor'
$env:PYTHONIOENCODING = 'utf-8'

if (-not (Test-Path (Join-Path $root 'vendor\PyInstaller'))) {
    throw "vendor\PyInstaller missing. Run: python tools\fetch_deps.py pyinstaller"
}

$pyArgs = @(
    '-m', 'PyInstaller',
    '--noconfirm', '--clean', '--windowed',
    '--name', 'PicKit',
    '--icon', 'assets\app.ico',
    '--paths', 'vendor',
    '--hidden-import', 'pystray._win32',
    '--collect-data', 'tkinterdnd2',
    '--add-data', 'assets;assets',
    '--exclude-module', 'numpy',
    '--exclude-module', 'pytest',
    '--exclude-module', 'matplotlib',
    '--exclude-module', 'pandas',
    '--exclude-module', 'scipy',
    'launcher.py'
)
python @pyArgs

$size = (Get-ChildItem dist\PicKit -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB
Write-Host ("Build finished: {0} ({1:N1} MB)" -f (Join-Path $root 'dist\PicKit\PicKit.exe'), $size)
