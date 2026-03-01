# Flash Navigator - Start (no Docker required)
# Prerequisite: run .\setup.ps1 once first.
# Usage: .\start.ps1

$root = $PSScriptRoot

if (-not (Test-Path "$root\backend\.venv\Scripts\uvicorn.exe")) {
    Write-Host "ERROR: backend\.venv not found. Run .\setup.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path "$root\frontend\node_modules")) {
    Write-Host "ERROR: frontend\node_modules not found. Run .\setup.ps1 first." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Starting Flash Navigator..." -ForegroundColor Cyan

# Backend window
$python = "$root\backend\.venv\Scripts\python.exe"
$backendCmd = "Set-Location '$root\backend'; Write-Host 'Backend: http://localhost:7999' -ForegroundColor Yellow; & '$python' run.py"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd

Start-Sleep -Seconds 2

# Frontend window
$frontendCmd = "Set-Location '$root\frontend'; Write-Host 'Frontend: http://localhost:3000' -ForegroundColor Yellow; npm run dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd

Write-Host ""
Write-Host "  Backend  -> http://localhost:7999" -ForegroundColor Green
Write-Host "  Frontend -> http://localhost:3000" -ForegroundColor Green
Write-Host ""
Write-Host "Close the two new windows to stop the services." -ForegroundColor DarkGray
Write-Host ""