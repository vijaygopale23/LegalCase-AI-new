$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

Push-Location -LiteralPath $root
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
    }

    $pythonExecutable = Join-Path $root '.venv\Scripts\python.exe'
    & $pythonExecutable -m pip install -r backend/requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    & $pythonExecutable -m scripts.init_env
    if ($LASTEXITCODE -ne 0) { throw 'Could not initialize the environment configuration.' }

    Push-Location -LiteralPath (Join-Path $root 'frontend')
    try {
        npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    } finally {
        Pop-Location
    }
    Write-Host 'Setup complete. Run .\start.cmd from the project directory.'
} finally {
    Pop-Location
}
