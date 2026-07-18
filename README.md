# Resume Builder API

AI-powered resume tailoring system that generates targeted resumes based on job descriptions using RAG, LLM guardrails, and automated evaluation.

## Overview

Fully implemented system with 5 integrated phases:

- **Phase B1**: Core backend (FastAPI, PostgreSQL, Azure OpenAI/Gemini)
- **Phase B2**: RAG-based resume chunking and semantic retrieval (FAISS)
- **Phase B3**: Guardrails with claim extraction and evidence validation
- **Phase B4**: Resume evaluation metrics (ATS scoring, alignment)
- **Phase B5**: Multi-format export (PDF, DOCX)

**Status**: ✅ Production-ready | 60+ files | 12 API endpoints | ~6,000 LOC

## Tech Stack

- **Framework**: FastAPI 0.109+ with uvicorn
- **Database**: PostgreSQL with async SQLAlchemy 2.0+
- **LLM**: Azure OpenAI or Gemini API (GPT-4o, GPT-4o-mini)
- **Embeddings**: text-embedding-3-large (1536 dimensions)
- **Vector Store**: FAISS-CPU (local) or Azure Cognitive Search
- **Export**: ReportLab (PDF), python-docx (DOCX)
- **Parser**: pdfplumber, python-docx
- **Python**: 3.11+

## Quick Start

### 1. Setup Environment

```powershell
# Run automated setup (creates venv, installs all dependencies)
.\setup_server.ps1
```

This script:

- Creates Python virtual environment
- Installs all 40+ required packages
- Creates `.env` from template
- Validates installation

### 2. Configure Environment Variables

Edit `.env` with your credentials:

```bash
# Database (PostgreSQL required)
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/resume_builder

# LLM Provider: Choose Gemini or Azure OpenAI
OPENAI_API_KEY=your-api-key

# For Gemini:
OPENAI_API_BASE=https://generativelanguage.googleapis.com/

# For Azure OpenAI:
# OPENAI_API_BASE=https://your-resource.openai.azure.com/

# Model deployments
GPT4O_DEPLOYMENT=gpt-4o
GPT4O_MINI_DEPLOYMENT=gpt-4o-mini
EMBEDDING_DEPLOYMENT=text-embedding-3-large

# Vector Store (default: FAISS)
VECTOR_STORE_TYPE=faiss  # or 'azure'

# Optional: Azure Search
# AZURE_SEARCH_ENDPOINT=https://your-search.search.windows.net
# AZURE_SEARCH_API_KEY=your-search-key
```

### 3. Start PostgreSQL

```powershell
# Ensure PostgreSQL is running
# Windows: Services → PostgreSQL
# Or Docker: docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:latest

# Create database
createdb -U postgres resume_builder
```

### 4. Start the Server

```powershell
.\run.ps1
```

**Access Points:**

- API Server: http://localhost:8000
- Interactive Docs (Swagger): http://localhost:8000/docs
- OpenAPI Schema: http://localhost:8000/openapi.json
- Health Check: http://localhost:8000/health

## Testing

### Quick Validation (5 seconds)

```powershell
# In a separate terminal
.\test_api_quick.ps1
```

Tests health, root, job analysis, templates, and docs endpoints.

### Full Workflow Test

```powershell
.\test_workflow_simple.ps1
```

Tests complete end-to-end workflow:

1. Upload resume (PDF/DOCX)
2. Analyze job description
3. Generate tailored resume
4. Compare with original
5. Export to PDF/DOCX

### Python Alternative

```powershell
python test_workflow.py
```

### System Validation

```powershell
.\validate.ps1
```

Checks:

- Virtual environment
- Dependencies
- Configuration files
- All Python modules
- Database models
- API routers
- Phase implementations

## API Endpoints

### Phase B1 - Core

| Endpoint                    | Method | Description                            |
| --------------------------- | ------ | -------------------------------------- |
| `/health`                   | GET    | Health check                           |
| `/`                         | GET    | API root info                          |
| `/resumes/upload`           | POST   | Upload resume (PDF/DOCX)               |
| `/job-descriptions/analyze` | POST   | Analyze job description                |
| `/generation/generate`      | POST   | Generate tailored resume (prompt-only) |

### Phase B2 - RAG

| Endpoint                        | Method | Description                 |
| ------------------------------- | ------ | --------------------------- |
| `/generation/generate-with-rag` | POST   | Generate with RAG retrieval |

### Phase B3 - Guardrails

| Endpoint                               | Method | Description              |
| -------------------------------------- | ------ | ------------------------ |
| `/generation/generate-with-guardrails` | POST   | Generate with validation |

### Phase B4 - Evaluation

| Endpoint                        | Method | Description     |
| ------------------------------- | ------ | --------------- |
| `/evaluation/compare`           | POST   | Compare resumes |
| `/evaluation/score/{resume_id}` | GET    | Get ATS score   |

### Phase B5 - Export

| Endpoint                       | Method | Description              |
| ------------------------------ | ------ | ------------------------ |
| `/export/pdf/{generation_id}`  | POST   | Export to PDF            |
| `/export/docx/{generation_id}` | POST   | Export to DOCX           |
| `/export/templates`            | GET    | List available templates |

## Architecture

```
app/
├── api/                    # FastAPI routes and dependencies
│   └── routers/           # API endpoint routers
├── core/                  # Configuration, logging, errors
├── domain/                # Pure domain models
│   ├── resume.py
│   ├── job.py
│   └── generation.py
├── services/              # Business logic
│   ├── ingestion/        # Resume parsing and chunking
│   ├── job_analysis/     # Job description analysis
│   ├── generation/       # Resume generation orchestration
│   ├── retrieval/        # RAG retrieval engine
│   ├── guardrails/       # Claim extraction & validation
│   ├── evaluation/       # Metrics and scoring
│   └── export/           # PDF/DOCX export
└── infra/                # External integrations
    ├── db/               # SQLAlchemy models & repositories
    │   ├── models/
    │   └── repositories/
    ├── llm/              # OpenAI/Gemini client
    └── vectorstore/      # FAISS/Azure Search
```

### Design Principles

1. **Groundedness First**: No hallucinations - all content traceable to source
2. **Clean Architecture**: Domain → Services → API layers
3. **Model-Agnostic**: Switch between GPT-4o/GPT-4o-mini easily
4. **Versioned Prompts**: All prompts stored as versioned templates
5. **Async Throughout**: Full async/await pattern
6. **Type Safety**: Pydantic models for all data structures

## Key Features

### Phase B1 - Core Backend

- Resume upload (PDF/DOCX parsing)
- Job description analysis with structured output
- Prompt-based generation with versioned templates
- PostgreSQL persistence with async SQLAlchemy

### Phase B2 - RAG & Indexing

- Semantic resume chunking (section + sliding window)
- FAISS vector store with embeddings
- RAG-enhanced retrieval for generation
- Azure Cognitive Search support

### Phase B3 - Guardrails

- Claim extraction from generated content
- Evidence validation against source chunks
- Assembler with citation tracking
- Groundedness scoring

### Phase B4 - Evaluation

- ATS keyword scoring
- Alignment metrics (job-resume fit)
- Comparative analysis (before/after)
- Quantified improvement scores

### Phase B5 - Export

- PDF export with ReportLab
- DOCX export with python-docx
- Template-based formatting (professional, modern)
- Metadata preservation

## Troubleshooting

### Server Won't Start

**Issue**: Port 8000 already in use

```powershell
# Find process using port 8000
netstat -ano | findstr 8000
# Kill process by PID
taskkill /PID <pid> /F
```

**Issue**: Database connection fails

```powershell
# Check PostgreSQL is running
psql -U postgres -c "SELECT version();"
# Verify DATABASE_URL in .env
```

**Issue**: OpenAI API errors

- Check `OPENAI_API_KEY` is valid
- Verify `OPENAI_API_BASE` URL is correct
- For Gemini: Use `https://generativelanguage.googleapis.com/`
- For Azure: Use `https://your-resource.openai.azure.com/`

### Pylance Import Errors in VS Code

**Issue**: "Import 'fastapi' could not be resolved"

**Solution**:

1. Press `Ctrl+Shift+P`
2. Type: "Python: Select Interpreter"
3. Choose: `.\venv\Scripts\python.exe`
4. Reload VS Code: `Ctrl+Shift+P` → "Developer: Reload Window"

The `.vscode/settings.json` file should already be configured with the correct interpreter path.

### Test Failures

**Issue**: 422 Unprocessable Entity errors

**Solution**: Ensure payloads match API schemas:

```json
// Job analysis endpoint
{
  "job_description": "Full job text here"
}

// NOT: {"raw_text": "...", "company": "...", "role": "..."}
```

## Documentation

- **[ARCHITECTURE.md](ARCHITECTURE.md)**: Detailed system architecture
- **[TESTING_GUIDE.md](TESTING_GUIDE.md)**: Comprehensive testing guide
- **[COMPLETE_API_REFERENCE.md](COMPLETE_API_REFERENCE.md)**: Full API reference
- **[CHECKLIST.md](CHECKLIST.md)**: Implementation checklist
- **Interactive Docs**: http://localhost:8000/docs (Swagger UI)

## Project Structure

```
ResumeProject/
├── app/                   # Application code
├── prompts/              # Versioned prompt templates
│   └── v1/
│       ├── summary.md
│       ├── skills.md
│       └── role_bullets.md
├── storage/              # Uploaded files (blobs/)
├── test_data/            # Test data files
├── tests/                # Unit tests
├── .env                  # Environment configuration
├── .gitignore
├── requirements.txt      # Python dependencies
├── pyproject.toml        # Project metadata
├── run.ps1              # Start server
├── setup_server.ps1     # Automated setup
├── test_api_quick.ps1   # Quick API test
├── test_workflow_simple.ps1  # Full workflow test
├── test_workflow.py     # Python test script
├── validate.ps1         # System validation
└── README.md            # This file
```

## Development

### Adding New Features

1. **Domain Model**: Start with pure domain models in `app/domain/`
2. **Service**: Implement business logic in `app/services/`
3. **Repository**: Add database operations in `app/infra/db/repositories/`
4. **Router**: Create API endpoints in `app/api/routers/`
5. **Tests**: Add tests in `tests/` directory

### Code Style

- **Formatter**: Black (configured in `pyproject.toml`)
- **Linter**: Flake8
- **Type Checking**: MyPy with strict mode
- **Imports**: Absolute imports preferred

### Running Tests

```powershell
# Activate venv first
.\venv\Scripts\Activate.ps1

# Run all tests
pytest

# Run specific test file
pytest tests/test_services.py

# Run with coverage
pytest --cov=app tests/
```

## Environment Variables Reference

| Variable                | Required | Default                  | Description                         |
| ----------------------- | -------- | ------------------------ | ----------------------------------- |
| `DATABASE_URL`          | Yes      | -                        | PostgreSQL connection string        |
| `OPENAI_API_KEY`        | Yes      | -                        | API key for LLM provider            |
| `OPENAI_API_BASE`       | Yes      | -                        | Base URL for API (Gemini/Azure)     |
| `GPT4O_DEPLOYMENT`      | Yes      | `gpt-4o`                 | GPT-4o model name                   |
| `GPT4O_MINI_DEPLOYMENT` | Yes      | `gpt-4o-mini`            | GPT-4o-mini model name              |
| `EMBEDDING_DEPLOYMENT`  | Yes      | `text-embedding-3-large` | Embedding model                     |
| `VECTOR_STORE_TYPE`     | No       | `faiss`                  | Vector store type (`faiss`/`azure`) |
| `AZURE_SEARCH_ENDPOINT` | No       | -                        | Azure Search endpoint (if using)    |
| `AZURE_SEARCH_API_KEY`  | No       | -                        | Azure Search API key (if using)     |
| `CORS_ORIGINS`          | No       | `*`                      | CORS allowed origins                |
| `LOG_LEVEL`             | No       | `INFO`                   | Logging level                       |

## License

Copyright © 2026. All rights reserved.

## Support

For issues or questions:

1. Check the [TESTING_GUIDE.md](TESTING_GUIDE.md)
2. Review API docs at http://localhost:8000/docs
3. Check server logs for detailed error messages
