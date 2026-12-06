$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$backend = $null

if (-not (Test-Path -LiteralPath $pythonExecutable) -or
    -not (Test-Path -LiteralPath (Join-Path $root '.env')) -or
    -not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\.bin\vite.cmd'))) {
    throw 'Run setup.cmd before launching LegalCase-AI.'
}

$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$backendError = Join-Path $logs 'backend-error.log'
Push-Location -LiteralPath $frontend
try {
    $backend = Start-Process -FilePath $pythonExecutable -WorkingDirectory $root -ArgumentList @(
        '-m', 'uvicorn', 'backend.app.main:create_app', '--factory', '--host', '127.0.0.1', '--port', '8000'
    ) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'backend.log') -RedirectStandardError $backendError -PassThru

    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        $backend.Refresh()
        if ($backend.HasExited) { break }
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 1
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch {
            Start-Sleep -Milliseconds 250
        }
    }
    $backend.Refresh()
    if (-not $ready -or $backend.HasExited) { throw "The API failed to start. See $backendError." }

    Write-Host 'SQLite migrations and API health check completed.'
    Write-Host 'LegalCase-AI is starting at http://127.0.0.1:5173. Press Ctrl+C to stop.'
    npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    if ($backend) {
        $backend.Refresh()
        if (-not $backend.HasExited) { Stop-Process -Id $backend.Id }
    }
    Pop-Location
}
