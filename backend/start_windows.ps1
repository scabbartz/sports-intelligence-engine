# SIE Backend — Windows PowerShell Startup
# ============================================
# Run this from PowerShell in the sie/backend directory
# after venv-win is created.

param(
    [switch]$Install,
    [switch]$Run,
    [switch]$Celery
)

$ErrorActionPreference = "Stop"
$VenvDir = ".\venv-win"
$VenvPython = "$VenvDir\Scripts\python.exe"
$VenvPip = "$VenvDir\Scripts\pip.exe"

# Ensure TMPDIR for large ML packages
$env:TMPDIR = "C:\temp\pip-temp"
New-Item -ItemType Directory -Force -Path $env:TMPDIR | Out-Null

if ($Install) {
    Write-Host "=== Installing SIE Backend Dependencies ===" -ForegroundColor Green
    & $VenvPip install --no-cache-dir pip --upgrade
    & $VenvPip install --no-cache-dir -e ".[dev]"
    Write-Host "Install complete!" -ForegroundColor Green
}

if ($Run) {
    Write-Host "=== Starting SIE FastAPI Server ===" -ForegroundColor Green
    Write-Host "Server: http://localhost:8000" -ForegroundColor Cyan
    Write-Host "Docs:   http://localhost:8000/docs" -ForegroundColor Cyan
    & $VenvPython -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
}

if ($Celery) {
    Write-Host "=== Starting Celery Worker ===" -ForegroundColor Green
    & $VenvPython -m celery -A app.celery_app worker --loglevel=info --pool=solo
}
