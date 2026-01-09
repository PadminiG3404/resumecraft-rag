# Resume Builder - Development Server

Write-Host "[START] Starting Resume Builder Backend..." -ForegroundColor Cyan
Write-Host ""

# Check if virtual environment exists
if (-not (Test-Path "venv")) {
    Write-Host "[ERROR] Virtual environment not found. Please run setup.ps1 first." -ForegroundColor Red
    exit 1
}

# Activate virtual environment
& .\venv\Scripts\Activate.ps1

# Check if .env exists
if (-not (Test-Path ".env")) {
    Write-Host "[WARN] .env file not found. Using .env.example as template." -ForegroundColor Yellow
    Write-Host "   Please configure your environment variables!" -ForegroundColor Yellow
    Write-Host ""
}

Write-Host "Starting FastAPI server on http://localhost:8000" -ForegroundColor Green
Write-Host "API Documentation: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Auto-reload enabled (development mode)" -ForegroundColor Green
Write-Host ""
Write-Host "Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host ""

# Start server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
