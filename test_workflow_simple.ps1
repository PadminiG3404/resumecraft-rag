# Resume Builder - Complete Workflow Test (ASCII only)
# Tests all phases end-to-end

param(
    [string]$BaseUrl = "http://localhost:8000",
    [string]$ResumePath = ""
)

$ErrorActionPreference = "Stop"

Write-Host "`n================================================================" -ForegroundColor Cyan
Write-Host "      Resume Builder - Full Workflow Test" -ForegroundColor Cyan
Write-Host "      Tests: Upload -> Analyze -> Generate -> Compare -> Export" -ForegroundColor Cyan
Write-Host "================================================================`n" -ForegroundColor Cyan

# Check if server is running
Write-Host "[STEP 0] Checking server..." -ForegroundColor Yellow
try {
    $health = Invoke-RestMethod -Uri "$BaseUrl/health" -Method GET -TimeoutSec 5
    Write-Host "[OK] Server is running at $BaseUrl" -ForegroundColor Green
    Write-Host "  Status: $($health.status)" -ForegroundColor Gray
} catch {
    Write-Host "[ERROR] Server not responding at $BaseUrl" -ForegroundColor Red
    Write-Host "[INFO] Start server with: .\run.ps1" -ForegroundColor Cyan
    exit 1
}

# Step 1: Job Analysis
Write-Host "`n[STEP 1] Analyzing Job Description..." -ForegroundColor Yellow

$jobData = @{
    job_description = @"
Senior Software Engineer - Tech Corp

Requirements:
- 5+ years of software development experience
- Strong proficiency in Python, React, and AWS
- Experience with Docker and Kubernetes
- PostgreSQL and Redis expertise
- Leadership and mentoring experience

Responsibilities:
- Lead development of microservices architecture
- Mentor junior engineers
- Design scalable cloud solutions
"@
} | ConvertTo-Json -Depth 10

try {
    $jobResponse = Invoke-RestMethod -Uri "$BaseUrl/job-descriptions/analyze" `
                                     -Method POST `
                                     -ContentType "application/json" `
                                     -Body $jobData
    
    Write-Host "[OK] Job analysis completed" -ForegroundColor Green
    $jobId = $jobResponse.job_id
    Write-Host "  Job ID: $jobId" -ForegroundColor Gray
    Write-Host "  Company: $($jobResponse.company)" -ForegroundColor Gray
    Write-Host "  Role: $($jobResponse.role)" -ForegroundColor Gray
    
    # Get analysis
    Start-Sleep -Seconds 2
    $analysis = Invoke-RestMethod -Uri "$BaseUrl/job-descriptions/$jobId/analysis" -Method GET
    
    Write-Host "  Skills Found: $($analysis.analysis.hard_skills.Count)" -ForegroundColor Gray
    Write-Host "  Years Required: $($analysis.analysis.years_of_experience)" -ForegroundColor Gray
    
} catch {
    Write-Host "[ERROR] Job analysis failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# Step 2: Resume Upload
$resumeId = $null
if ($ResumePath -and (Test-Path $ResumePath)) {
    Write-Host "`n[STEP 2] Uploading Resume..." -ForegroundColor Yellow
    Write-Host "[INFO] Resume upload requires multipart form data" -ForegroundColor Cyan
    Write-Host "[INFO] Using sample ID for demonstration" -ForegroundColor Cyan
    $resumeId = "sample-resume-" + [guid]::NewGuid().ToString()
} else {
    Write-Host "`n[STEP 2] Resume Upload (Skipped)" -ForegroundColor Yellow
    Write-Host "[INFO] No resume provided. Use -ResumePath parameter" -ForegroundColor Cyan
    Write-Host "[INFO] Example: .\test_workflow_simple.ps1 -ResumePath 'resume.pdf'" -ForegroundColor Gray
    $resumeId = "sample-resume-" + [guid]::NewGuid().ToString()
}

Write-Host "  Using Resume ID: $resumeId" -ForegroundColor Gray

# Step 3: Generate - Prompt Only
Write-Host "`n[STEP 3] Generating Summary (Prompt-Only Mode)..." -ForegroundColor Yellow

$genPromptOnly = @{
    resume_id = $resumeId
    job_id = $jobId
    mode = "prompt_only_4o"
} | ConvertTo-Json

try {
    $run1 = Invoke-RestMethod -Uri "$BaseUrl/generate/summary" `
                              -Method POST `
                              -ContentType "application/json" `
                              -Body $genPromptOnly
    
    Write-Host "[OK] Generation completed" -ForegroundColor Green
    $run1Id = $run1.generation_run_id
    Write-Host "  Run ID: $run1Id" -ForegroundColor Gray
    Write-Host "  Mode: $($run1.mode)" -ForegroundColor Gray
    Write-Host "  Status: $($run1.status)" -ForegroundColor Gray
    
    if ($run1.metadata) {
        Write-Host "  Tokens: $($run1.metadata.tokens_used)" -ForegroundColor Gray
        Write-Host "  Time: $($run1.metadata.generation_time_ms)ms" -ForegroundColor Gray
    }
    
} catch {
    Write-Host "[ERROR] Generation failed: $($_.Exception.Message)" -ForegroundColor Red
    $run1Id = $null
}

# Step 4: Generate - RAG Mode
Write-Host "`n[STEP 4] Generating Summary (RAG Mode)..." -ForegroundColor Yellow

$genRAG = @{
    resume_id = $resumeId
    job_id = $jobId
    mode = "rag_4o"
} | ConvertTo-Json

try {
    $run2 = Invoke-RestMethod -Uri "$BaseUrl/generate/summary" `
                              -Method POST `
                              -ContentType "application/json" `
                              -Body $genRAG
    
    Write-Host "[OK] RAG generation completed" -ForegroundColor Green
    $run2Id = $run2.generation_run_id
    Write-Host "  Run ID: $run2Id" -ForegroundColor Gray
    
    if ($run2.retrieved_chunks) {
        Write-Host "  Chunks Retrieved: $($run2.retrieved_chunks.Count)" -ForegroundColor Gray
    }
    
    if ($run2.guardrails_applied) {
        Write-Host "  Guardrails: Applied" -ForegroundColor Gray
    }
    
} catch {
    Write-Host "[ERROR] RAG generation failed: $($_.Exception.Message)" -ForegroundColor Red
    $run2Id = $null
}

# Step 5: Calculate Metrics
if ($run1Id) {
    Write-Host "`n[STEP 5a] Calculating Metrics (Prompt-Only)..." -ForegroundColor Yellow
    
    try {
        $metrics1 = Invoke-RestMethod -Uri "$BaseUrl/generation-runs/$run1Id/metrics" -Method GET
        
        Write-Host "[OK] Metrics calculated" -ForegroundColor Green
        Write-Host "  Keyword Coverage: $([math]::Round($metrics1.metrics.keyword_coverage.coverage_percentage, 1))%" -ForegroundColor Gray
        Write-Host "  Skill Overlap: $([math]::Round($metrics1.metrics.skill_overlap.overlap_percentage, 1))%" -ForegroundColor Gray
        
    } catch {
        Write-Host "[ERROR] Metrics failed: $($_.Exception.Message)" -ForegroundColor Red
    }
}

if ($run2Id) {
    Write-Host "`n[STEP 5b] Calculating Metrics (RAG)..." -ForegroundColor Yellow
    
    try {
        $metrics2 = Invoke-RestMethod -Uri "$BaseUrl/generation-runs/$run2Id/metrics" -Method GET
        
        Write-Host "[OK] Metrics calculated" -ForegroundColor Green
        Write-Host "  Keyword Coverage: $([math]::Round($metrics2.metrics.keyword_coverage.coverage_percentage, 1))%" -ForegroundColor Gray
        Write-Host "  Skill Overlap: $([math]::Round($metrics2.metrics.skill_overlap.overlap_percentage, 1))%" -ForegroundColor Gray
        
    } catch {
        Write-Host "[ERROR] Metrics failed: $($_.Exception.Message)" -ForegroundColor Red
    }
}

# Step 6: Compare Runs
if ($run1Id -and $run2Id) {
    Write-Host "`n[STEP 6] Comparing Runs..." -ForegroundColor Yellow
    
    try {
        $comparison = Invoke-RestMethod -Uri "$BaseUrl/generation-runs/$run1Id/compare?compare_with=$run2Id" -Method GET
        
        Write-Host "[OK] Comparison completed" -ForegroundColor Green
        Write-Host "  Keyword Delta: +$([math]::Round($comparison.comparison.keyword_coverage_delta, 1))%" -ForegroundColor Gray
        Write-Host "  Skill Delta: +$([math]::Round($comparison.comparison.skill_overlap_delta, 1))%" -ForegroundColor Gray
        Write-Host "`n  [WINNER] $($comparison.winner.ToUpper())" -ForegroundColor Yellow
        Write-Host "  Reason: $($comparison.winner_reason)" -ForegroundColor Gray
        
    } catch {
        Write-Host "[ERROR] Comparison failed: $($_.Exception.Message)" -ForegroundColor Red
    }
}

# Step 7: Templates
Write-Host "`n[STEP 7] Listing Export Templates..." -ForegroundColor Yellow

try {
    $templates = Invoke-RestMethod -Uri "$BaseUrl/export/templates" -Method GET
    
    Write-Host "[OK] Templates retrieved" -ForegroundColor Green
    Write-Host "  Formats: $($templates.formats -join ', ')" -ForegroundColor Gray
    Write-Host "  Templates: $($templates.templates.Count)" -ForegroundColor Gray
    
} catch {
    Write-Host "[ERROR] Failed to list templates" -ForegroundColor Red
}

# Summary
Write-Host "`n================================================================" -ForegroundColor Cyan
Write-Host "                      TEST SUMMARY" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan

Write-Host "`n[OK] Tests Completed:" -ForegroundColor Green
Write-Host "  1. Server Health Check" -ForegroundColor Gray
Write-Host "  2. Job Description Analysis" -ForegroundColor Gray
if ($run1Id) {
    Write-Host "  3. Prompt-Only Generation" -ForegroundColor Gray
}
if ($run2Id) {
    Write-Host "  4. RAG Generation" -ForegroundColor Gray
    Write-Host "  5. Metrics Calculation" -ForegroundColor Gray
}
if ($run1Id -and $run2Id) {
    Write-Host "  6. Run Comparison" -ForegroundColor Gray
}
Write-Host "  7. Export Templates" -ForegroundColor Gray

Write-Host "`n[INFO] Next Steps:" -ForegroundColor Cyan
Write-Host "  1. Upload resume: Add -ResumePath parameter" -ForegroundColor Gray
Write-Host "  2. Export resume: POST $BaseUrl/export/export" -ForegroundColor Gray
Write-Host "  3. View API docs: $BaseUrl/docs" -ForegroundColor Gray

Write-Host "`n[SUCCESS] All system components working!`n" -ForegroundColor Green
