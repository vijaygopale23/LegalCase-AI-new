$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$backend = $null

function Get-LaunchPort([string]$name, [int]$defaultPort) {
    $value = [Environment]::GetEnvironmentVariable($name)
    if (-not $value) { return $defaultPort }
    $port = 0
    if (-not [int]::TryParse($value, [ref]$port) -or $port -lt 1024 -or $port -gt 65535) {
        throw "$name must be an integer from 1024 to 65535."
    }
    return $port
}

if (-not (Test-Path -LiteralPath $pythonExecutable) -or
    -not (Test-Path -LiteralPath (Join-Path $root '.env')) -or
    -not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\.bin\vite.cmd'))) {
    throw 'Run setup.cmd before launching LegalCase-AI.'
}

$frontendPort = Get-LaunchPort 'LEGALCASE_FRONTEND_PORT' 5173
$apiPort = Get-LaunchPort 'LEGALCASE_API_PORT' 8000
if ($frontendPort -eq $apiPort) { throw 'Choose different ports for the website and the API.' }
$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
$occupied = $listeners | Where-Object {
    $_.Port -in @($frontendPort, $apiPort) -and
    $_.Address -in @([Net.IPAddress]::Loopback, [Net.IPAddress]::Any, [Net.IPAddress]::IPv6Any)
} | Select-Object -First 1
if ($occupied) {
    throw "Port $($occupied.Port) is already in use. Set LEGALCASE_FRONTEND_PORT or LEGALCASE_API_PORT to a free port before running start.cmd."
}

$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$backendError = Join-Path $logs 'backend-error.log'
Push-Location -LiteralPath $frontend
try {
    $backend = Start-Process -FilePath $pythonExecutable -WorkingDirectory $root -ArgumentList @(
        '-m', 'uvicorn', 'backend.app.main:create_app', '--factory', '--host', '127.0.0.1', '--port', $apiPort
    ) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'backend.log') -RedirectStandardError $backendError -PassThru

    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        $backend.Refresh()
        if ($backend.HasExited) { break }
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:${apiPort}/api/health" -TimeoutSec 1
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch {
            Start-Sleep -Milliseconds 250
        }
    }
    $backend.Refresh()
    if (-not $ready -or $backend.HasExited) { throw "The API failed to start. See $backendError." }

    Write-Host 'SQLite migrations and API health check completed.'
    Write-Host "LegalCase-AI is starting at http://127.0.0.1:$frontendPort. Press Ctrl+C to stop."
    npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    if ($backend) {
        $backend.Refresh()
        if (-not $backend.HasExited) { Stop-Process -Id $backend.Id }
    }
    Pop-Location
}
