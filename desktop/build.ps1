# Builds the Windows installer of LOXIC.AI. See desktop/README.md for the tools it needs.
# -Tools: the folder with the portable compilers (mingw64, rustup, cargo).
param([string]$Tools = 'D:\LOXIC-Build')

$ErrorActionPreference = 'Stop'
if ($Tools -match ' ') { throw 'The C compiler does not work in a folder with a space in its name.' }
$root = Split-Path $PSScriptRoot
function Assert-LastExit($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." }
}

$env:RUSTUP_HOME = Join-Path $Tools 'rustup'
$env:CARGO_HOME = Join-Path $Tools 'cargo'
$env:CARGO_TARGET_DIR = Join-Path $Tools 'target'
$env:PATH = "$(Join-Path $env:CARGO_HOME 'bin');$(Join-Path $Tools 'mingw64\bin');$env:PATH"

npm.cmd run build --prefix (Join-Path $root 'frontend')
Assert-LastExit 'Building the interface'
& (Join-Path $root 'backend\.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'runtime.py')
Assert-LastExit 'Collecting Python and the backend'

Push-Location $PSScriptRoot
try {
    if (-not (Test-Path 'node_modules')) { npm.cmd ci; Assert-LastExit 'Installing the Tauri tool' }
    npx.cmd tauri build
    Assert-LastExit 'Building the installer'
}
finally { Pop-Location }
Get-ChildItem (Join-Path $env:CARGO_TARGET_DIR 'release\bundle\nsis\*.exe') | Select-Object FullName, Length
