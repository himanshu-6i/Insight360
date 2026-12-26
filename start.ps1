# Launch Insight360 Backend (8000) and Frontend (5173) in separate terminals
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendPy = Join-Path $root "backend\.venv\Scripts\python.exe"

Write-Host "Starting Insight360 FastAPI backend on http://localhost:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; & '$backendPy' -m uvicorn app.main:app --reload --port 8000"

Start-Sleep -Seconds 2

Write-Host "Starting Insight360 React frontend on http://localhost:5173 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm.cmd run dev"

Write-Host "Insight360 launched! Open http://localhost:5173" -ForegroundColor Yellow
