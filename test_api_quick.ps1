# Quick API Test - Fast validation (ASCII only)

$BASE = "http://localhost:8000"

function Test-Endpoint($name, $method, $url, $body = $null) {
    Write-Host "Testing: $name..." -NoNewline
    try {
        if ($body) {
            $response = Invoke-RestMethod -Uri $url -Method $method -Body $body -ContentType "application/json"
        } else {
            $response = Invoke-RestMethod -Uri $url -Method $method
        }
        Write-Host " [OK]" -ForegroundColor Green
        return $response
    } catch {
        Write-Host " [FAIL] $($_.Exception.Message)" -ForegroundColor Red
        return $null
    }
}

Write-Host "`n[TEST] Quick API Test`n" -ForegroundColor Cyan

# Test 1: Health
Test-Endpoint "Health Check" "GET" "$BASE/health"

# Test 2: Root
Test-Endpoint "API Root" "GET" "$BASE/"

# Test 3: Job Analysis
$jobBody = @{
    job_description = "Senior Developer with 5+ years Python, AWS, Docker experience"
} | ConvertTo-Json

$job = Test-Endpoint "Job Analysis" "POST" "$BASE/job-descriptions/analyze" $jobBody

if ($job) {
    Write-Host "  -> Job ID: $($job.job_id)" -ForegroundColor Gray
    
    # Wait and get analysis
    Start-Sleep -Seconds 1
    $analysis = Test-Endpoint "Get Analysis" "GET" "$BASE/job-descriptions/$($job.job_id)/analysis"
    
    if ($analysis) {
        Write-Host "  -> Skills: $($analysis.analysis.hard_skills.Count)" -ForegroundColor Gray
    }
}

# Test 4: Templates
$templates = Test-Endpoint "Export Templates" "GET" "$BASE/export/templates"

if ($templates) {
    Write-Host "  -> Formats: $($templates.formats -join ', ')" -ForegroundColor Gray
    Write-Host "  -> Templates: $($templates.templates.Count)" -ForegroundColor Gray
}

# Test 5: API Docs
Test-Endpoint "OpenAPI Docs" "GET" "$BASE/docs"
Test-Endpoint "OpenAPI Schema" "GET" "$BASE/openapi.json"

Write-Host "`n[OK] Quick test complete! Server is operational.`n" -ForegroundColor Green
Write-Host "For full workflow test, run: .\test_workflow_simple.ps1`n" -ForegroundColor Cyan
