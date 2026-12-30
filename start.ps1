# Starts LOXIC.AI: sets up what is missing, runs backend and frontend.
# Press Ctrl+C to stop both. Use -NoBrowser to skip opening the browser.
param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$requirements = Join-Path $backend 'requirements-dev.txt'

function Assert-LastExit($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." }
}

foreach ($port in 8765, 5173) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Is LOXIC.AI already running?"
    }
}

if (-not (Test-Path $python)) {
    Write-Host 'First run: creating the Python environment...'
    py -3.13 -m venv (Join-Path $backend '.venv')
    Assert-LastExit 'Creating the Python environment (is Python 3.13 installed?)'
}

# Reinstall only when a requirements file changed since the last install.
$stamp = Join-Path $backend '.venv\installed.txt'
$wanted = (Get-ChildItem $backend -Filter 'requirements*.txt' | Get-FileHash).Hash -join ' '
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $wanted) {
    Write-Host 'Installing backend packages...'
    & $python -m pip install --quiet --disable-pip-version-check -r $requirements
    Assert-LastExit 'Installing backend packages'
    Set-Content $stamp $wanted
}

# npm keeps its own record of what is installed; it is older than the lock file after an update.
$installed = Join-Path $frontend 'node_modules\.package-lock.json'
$lock = Join-Path $frontend 'package-lock.json'
if (-not (Test-Path $installed) -or (Get-Item $installed).LastWriteTime -lt (Get-Item $lock).LastWriteTime) {
    Write-Host 'Installing frontend packages...'
    npm.cmd ci --prefix $frontend
    Assert-LastExit 'Installing frontend packages'
}

$server = $null
Push-Location $frontend
try {
    $server = Start-Process $python -WorkingDirectory $backend -NoNewWindow -PassThru -ArgumentList `
        '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8765', '--reload', '--reload-dir', 'app'
    $viteArgs = @('node_modules/vite/bin/vite.js')
    if (-not $NoBrowser) { $viteArgs += '--open' }
    node @viteArgs
}
finally {
    Pop-Location
    # /T also stops the reload worker that uvicorn starts.
    if ($server -and -not $server.HasExited) { taskkill /PID $server.Id /T /F | Out-Null }
}
