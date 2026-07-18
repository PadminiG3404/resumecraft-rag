# System Validation Script - Checks if all components are ready
# ASCII only - no Unicode/emoji characters

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "           Resume Builder - System Validation                  " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

$checks_passed = 0
$checks_failed = 0

function Test-Check {
    param(
        [string]$Name,
        [scriptblock]$Test,
        [string]$SuccessMessage,
        [string]$FailMessage,
        [string]$FixHint
    )
    
    Write-Host "Checking: $Name" -ForegroundColor Yellow -NoNewline
    
    try {
        $result = & $Test
        if ($result) {
            Write-Host " [OK]" -ForegroundColor Green
            if ($SuccessMessage) {
                Write-Host "  -> $SuccessMessage" -ForegroundColor Gray
            }
            $script:checks_passed++
            return $true
        } else {
            Write-Host " [FAIL]" -ForegroundColor Red
            if ($FailMessage) {
                Write-Host "  -> $FailMessage" -ForegroundColor Red
            }
            if ($FixHint) {
                Write-Host "  FIX: $FixHint" -ForegroundColor Yellow
            }
            $script:checks_failed++
            return $false
        }
    } catch {
        Write-Host " [FAIL]" -ForegroundColor Red
        Write-Host "  -> Error: $($_.Exception.Message)" -ForegroundColor Red
        if ($FixHint) {
            Write-Host "  FIX: $FixHint" -ForegroundColor Yellow
        }
        $script:checks_failed++
        return $false
    }
}

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " Environment Checks" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

# Check 1: Python virtual environment
Test-Check -Name "Virtual Environment" `
    -Test { Test-Path "venv/Scripts/python.exe" } `
    -SuccessMessage "Virtual environment exists" `
    -FailMessage "Virtual environment not found" `
    -FixHint "Run: python -m venv venv"

# Check 2: .env file
Test-Check -Name ".env Configuration" `
    -Test { Test-Path ".env" } `
    -SuccessMessage ".env file found" `
    -FailMessage ".env file missing" `
    -FixHint "Copy .env.example to .env and configure"

if (Test-Path ".env") {
    # Check 3: DATABASE_URL
    $envContent = Get-Content ".env" -Raw
    Test-Check -Name "DATABASE_URL" `
        -Test { $envContent -match "DATABASE_URL=" } `
        -SuccessMessage "Database URL configured" `
        -FailMessage "DATABASE_URL not set" `
        -FixHint "Set DATABASE_URL in .env"
    
    # Check 4: OPENAI_API_KEY
    Test-Check -Name "OPENAI_API_KEY" `
        -Test { $envContent -match "OPENAI_API_KEY=" } `
        -SuccessMessage "OpenAI API key configured" `
        -FailMessage "OPENAI_API_KEY not set" `
        -FixHint "Set OPENAI_API_KEY in .env"
}

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " File Structure Checks" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

# Check 5: Main application file
Test-Check -Name "app/main.py" `
    -Test { Test-Path "app/main.py" } `
    -SuccessMessage "Main application file found"

# Check 6: Core modules
$coreFiles = @(
    "app/core/config.py",
    "app/core/logging.py",
    "app/domain/resume.py",
    "app/domain/job.py",
    "app/domain/generation.py"
)

$allCoreFilesExist = $true
foreach ($file in $coreFiles) {
    if (-not (Test-Path $file)) {
        $allCoreFilesExist = $false
        break
    }
}

Test-Check -Name "Core Modules" `
    -Test { $allCoreFilesExist } `
    -SuccessMessage "All core modules present"

# Check 7: API Routers
$routers = @(
    "app/api/routers/resumes.py",
    "app/api/routers/jobs.py",
    "app/api/routers/generation.py",
    "app/api/routers/evaluation.py",
    "app/api/routers/export.py"
)

$allRoutersExist = $true
foreach ($router in $routers) {
    if (-not (Test-Path $router)) {
        $allRoutersExist = $false
        break
    }
}

Test-Check -Name "API Routers (5)" `
    -Test { $allRoutersExist } `
    -SuccessMessage "All routers present (resumes, jobs, generation, evaluation, export)"

# Check 8: Phase B2 - RAG Components
$ragFiles = @(
    "app/services/ingestion/parser.py",
    "app/services/ingestion/chunker.py",
    "app/services/retrieval/engine.py",
    "app/infra/vectorstore/base.py"
)

$allRagFilesExist = $true
foreach ($file in $ragFiles) {
    if (-not (Test-Path $file)) {
        $allRagFilesExist = $false
        break
    }
}

Test-Check -Name "Phase B2 - RAG Components" `
    -Test { $allRagFilesExist } `
    -SuccessMessage "Parser, chunker, retrieval engine, vector store present"

# Check 9: Phase B3 - Guardrails
$guardrailFiles = @(
    "app/services/guardrails/claim_extractor.py",
    "app/services/guardrails/evidence_validator.py",
    "app/services/guardrails/assembler.py"
)

$allGuardrailsExist = $true
foreach ($file in $guardrailFiles) {
    if (-not (Test-Path $file)) {
        $allGuardrailsExist = $false
        break
    }
}

Test-Check -Name "Phase B3 - Guardrails" `
    -Test { $allGuardrailsExist } `
    -SuccessMessage "Claim extractor, evidence validator, assembler present"

# Check 10: Phase B4 - Evaluation
Test-Check -Name "Phase B4 - Evaluation" `
    -Test { Test-Path "app/services/evaluation/metrics.py" } `
    -SuccessMessage "Auto-metrics engine present"

# Check 11: Phase B5 - Export
Test-Check -Name "Phase B5 - Export" `
    -Test { Test-Path "app/services/export/exporter.py" } `
    -SuccessMessage "PDF/DOCX exporter present"

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " Directory Structure" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

# Check 12: Required directories
$dirs = @("prompts/v1", "uploads", "exports", "logs")
foreach ($dir in $dirs) {
    $exists = Test-Path $dir
    if ($exists) {
        Write-Host "  [OK] $dir" -ForegroundColor Green
    } else {
        Write-Host "  [WARN] $dir (will be created at runtime)" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " Python Packages" -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "Checking Python packages (in venv)..." -ForegroundColor Yellow
Write-Host "  INFO: To check packages: venv\Scripts\Activate.ps1; pip list" -ForegroundColor Gray
Write-Host "  INFO: To install: pip install -r requirements.txt" -ForegroundColor Gray

Write-Host ""
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "                    VALIDATION SUMMARY                          " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "[OK] Passed: $checks_passed" -ForegroundColor Green
Write-Host "[FAIL] Failed: $checks_failed" -ForegroundColor Red
Write-Host ""

if ($checks_failed -eq 0) {
    Write-Host "[SUCCESS] System validation passed! Ready to start server." -ForegroundColor Green
    Write-Host ""
    Write-Host "Next steps:" -ForegroundColor Cyan
    Write-Host "1. Install dependencies: pip install -r requirements.txt" -ForegroundColor Gray
    Write-Host "2. Run database migrations: alembic upgrade head" -ForegroundColor Gray
    Write-Host "3. Start server: .\run.ps1" -ForegroundColor Gray
    Write-Host "4. Run tests: .\test_system.ps1" -ForegroundColor Gray
    Write-Host ""
    exit 0
} else {
    Write-Host "[WARN] Some checks failed. Please fix the issues above." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Quick Setup:" -ForegroundColor Cyan
    Write-Host "1. Create venv: python -m venv venv" -ForegroundColor Gray
    Write-Host "2. Activate: venv\Scripts\Activate.ps1" -ForegroundColor Gray
    Write-Host "3. Install deps: pip install -r requirements.txt" -ForegroundColor Gray
    Write-Host "4. Copy .env: copy .env.example .env" -ForegroundColor Gray
    Write-Host "5. Configure .env with your DATABASE_URL and OPENAI_API_KEY" -ForegroundColor Gray
    Write-Host ""
    exit 1
}
