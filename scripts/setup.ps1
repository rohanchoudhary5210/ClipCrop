$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path ".venv/Scripts/python.exe")) {
    Write-Host "Creating local virtual environment (.venv)..."
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Installing ClipCrop and its development dependencies..."
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not (Test-Path -LiteralPath "config.json")) {
    .\.venv\Scripts\python.exe -m creatoros workspace init
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Running environment doctor check..."
.\.venv\Scripts\python.exe -m creatoros doctor
exit $LASTEXITCODE
