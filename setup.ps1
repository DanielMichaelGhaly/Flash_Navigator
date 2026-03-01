# Flash Navigator - Local Setup (no Docker required)
# Run ONCE: .\setup.ps1

$root = $PSScriptRoot
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "=== Flash Navigator - Local Setup ===" -ForegroundColor Cyan
Write-Host ""

# 1. Python virtual environment
Write-Host "[1/4] Creating Python virtual environment..." -ForegroundColor Yellow
Set-Location "$root\backend"
if (-not (Test-Path ".venv")) {
    python -m venv .venv
    Write-Host "      Created .venv" -ForegroundColor Green
} else {
    Write-Host "      .venv already exists, skipping." -ForegroundColor DarkGray
}

# 2. Python dependencies
Write-Host ""
Write-Host "[2/4] Installing Python dependencies..." -ForegroundColor Yellow
& ".\.venv\Scripts\pip.exe" install --upgrade pip --quiet
& ".\.venv\Scripts\pip.exe" install -r requirements.txt
Write-Host "      Done." -ForegroundColor Green

# 3. Playwright Chromium
Write-Host ""
Write-Host "[3/4] Installing Playwright Chromium..." -ForegroundColor Yellow
& ".\.venv\Scripts\playwright.exe" install chromium
Write-Host "      Done." -ForegroundColor Green

# 4. Node.js dependencies
Write-Host ""
Write-Host "[4/4] Installing Node.js dependencies..." -ForegroundColor Yellow
Set-Location "$root\frontend"
npm install
Write-Host "      Done." -ForegroundColor Green

Set-Location $root
Write-Host ""
Write-Host "=== Setup complete! Run .\start.ps1 to launch ===" -ForegroundColor Green
Write-Host ""