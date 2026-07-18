# Resume Builder - Architecture Overview

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLIENT / UI                              │
│                    (Future - Phase UI)                           │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTP/REST
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FASTAPI APPLICATION                         │
│                         (app/main.py)                            │
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
        ▼                    ▼                    ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│   RESUMES    │   │     JOBS     │   │  GENERATION  │
│   Router     │   │    Router    │   │   Router     │
└──────┬───────┘   └──────┬───────┘   └──────┬───────┘
       │                  │                   │
       │                  │                   │
┌──────┴──────────────────┴───────────────────┴────────┐
│                  API LAYER (app/api)                  │
│  • Routers        • Request/Response Models           │
│  • Dependencies   • Validation                        │
└────────────────────────────┬──────────────────────────┘
                             │
┌────────────────────────────┴──────────────────────────┐
│              SERVICE LAYER (app/services)             │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────┐ │
│  │   Upload     │  │     Job      │  │ Generation  │ │
│  │   Service    │  │   Analyzer   │  │ Orchestrator│ │
│  └──────────────┘  └──────────────┘  └─────────────┘ │
│                                                        │
│  Business Logic • Use Cases • Orchestration           │
└────────────────────────────┬──────────────────────────┘
                             │
┌────────────────────────────┴──────────────────────────┐
│              DOMAIN LAYER (app/domain)                │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────┐ │
│  │   Resume     │  │     Job      │  │ Generation  │ │
│  │   Entities   │  │   Entities   │  │  Entities   │ │
│  └──────────────┘  └──────────────┘  └─────────────┘ │
│                                                        │
│  Pure Python • No Infrastructure Dependencies         │
└─────────────────────────────────────────────┬─────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
        ▼                    ▼                    ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  DATABASE    │   │     LLM      │   │   STORAGE    │
│  (Infra)     │   │   (Infra)    │   │   (Infra)    │
└──────┬───────┘   └──────┬───────┘   └──────┬───────┘
       │                  │                   │
       ▼                  ▼                   ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│  PostgreSQL  │   │ Azure OpenAI │   │  File System │
│   + asyncpg  │   │   GPT-4o     │   │    Blobs     │
└──────────────┘   └──────────────┘   └──────────────┘
```

## Data Flow

### 1. Resume Upload Flow

```
User → POST /resumes/upload
  ↓
UploadService
  ├─ Validate file (type, size)
  ├─ Save to filesystem (storage/blobs)
  └─ Store metadata in DB
  ↓
ResumeRepository → PostgreSQL
  ↓
Return resume_id
```

### 2. Job Description Analysis Flow

```
User → POST /job-descriptions/analyze
  ↓
JobRepository (save JD)
  ↓
JobAnalyzer
  ├─ Load analysis prompt
  ├─ Call Azure OpenAI (GPT-4o-mini)
  └─ Parse JSON response
  ↓
JobRepository (save analysis)
  ↓
Return structured requirements
```

### 3. Resume Generation Flow (Prompt-only)

```
User → POST /generate/summary
  ↓
Validate resume_id + job_description_id
  ↓
GenerationOrchestrator
  ├─ Create GenerationRun
  ├─ Load prompt template (v1/summary.md)
  ├─ Format with job analysis + resume content
  ├─ Call Azure OpenAI (JSON mode)
  ├─ Parse and validate response
  ├─ Extract provenance metadata
  └─ Store GeneratedSection
  ↓
GenerationRepository → PostgreSQL
  ↓
Return generated content + metadata
```

## Layer Dependencies

```
┌─────────────────────────────────────────┐
│           API Layer                     │
│  (HTTP, Validation, Serialization)      │
└──────────────────┬──────────────────────┘
                   │ depends on
                   ▼
┌─────────────────────────────────────────┐
│         Service Layer                   │
│  (Business Logic, Use Cases)            │
└──────────────────┬──────────────────────┘
                   │ depends on
                   ▼
┌─────────────────────────────────────────┐
│         Domain Layer                    │
│  (Pure Entities, No Dependencies)       │
└─────────────────────────────────────────┘
                   ▲
                   │ implements
┌─────────────────────────────────────────┐
│      Infrastructure Layer               │
│  (Database, LLM, Storage)               │
└─────────────────────────────────────────┘
```

**Key Principle**: Domain layer has ZERO dependencies on infrastructure

## Component Interaction

### Resume Upload Sequence

```
Client → ResumeRouter
           ↓
       UploadService (validate, save file)
           ↓
       Resume Entity (domain)
           ↓
       ResumeRepository (persist)
           ↓
       ResumeModel (ORM) → PostgreSQL
```

### Generation Sequence

```
Client → GenerationRouter
           ↓
       GenerationOrchestrator
           ├─ Load Resume (ResumeRepository)
           ├─ Load JobAnalysis (JobRepository)
           ├─ Load Prompt (PromptRegistry)
           ├─ Call LLM (OpenAIClient)
           └─ Save Result (GenerationRepository)
           ↓
       GeneratedSection Entity
           ↓
       GeneratedSectionModel → PostgreSQL
```

## Technology Stack by Layer

### API Layer

- FastAPI 0.109+
- Pydantic v2 (validation)
- Python-multipart (file uploads)

### Service Layer

- Python 3.11+ async/await
- Business logic (pure Python)

### Domain Layer

- Python dataclasses
- Type hints
- No external dependencies

### Infrastructure Layer

**Database:**

- PostgreSQL 14+
- SQLAlchemy 2.0 (async)
- asyncpg driver

**LLM:**

- Azure OpenAI
- openai Python SDK
- GPT-4o / GPT-4o-mini

**Storage:**

- Local filesystem (for now)
- Azure Blob Storage (future)

**Configuration:**

- pydantic-settings
- python-dotenv

**Logging:**

- Python logging
- JSON formatter
- Context variables

## Database Schema

```
┌──────────────────┐      ┌──────────────────────┐
│    resumes       │      │  job_descriptions    │
├──────────────────┤      ├──────────────────────┤
│ id (PK)          │      │ id (PK)              │
│ filename         │      │ raw_text             │
│ file_path        │      │ role                 │
│ status           │      │ status               │
│ parsed_text      │      │ created_at           │
│ created_at       │      └──────────────────────┘
└──────────────────┘              │
                                  │ 1:1
                                  ▼
                      ┌──────────────────────┐
                      │   job_analyses       │
                      ├──────────────────────┤
                      │ id (PK)              │
                      │ job_description_id   │
                      │ role                 │
                      │ hard_skills (JSON)   │
                      │ soft_skills (JSON)   │
                      │ must_have (JSON)     │
                      │ nice_to_have (JSON)  │
                      └──────────────────────┘

┌──────────────────────┐
│  generation_runs     │
├──────────────────────┤
│ id (PK)              │
│ resume_id (FK)       │
│ job_description_id   │
│ mode                 │
│ model_name           │
│ status               │
│ prompt_version       │
└──────────────────────┘
          │ 1:N
          ▼
┌──────────────────────┐
│ generated_sections   │
├──────────────────────┤
│ id (PK)              │
│ generation_run_id    │
│ section_type         │
│ content (TEXT)       │
│ confidence_score     │
│ source_chunks (JSON) │
│ metadata (JSON)      │
└──────────────────────┘
```

## Prompt System Architecture

```
┌────────────────────────────────────┐
│      Prompt Registry               │
│  (Singleton, Cached)               │
└─────────────────┬──────────────────┘
                  │
        ┌─────────┼─────────┐
        ▼         ▼         ▼
   ┌─────┐   ┌─────┐   ┌─────┐
   │ v1/ │   │ v2/ │   │ v3/ │
   └─────┘   └─────┘   └─────┘
      │
      ├─ summary.md        (Professional Summary)
      ├─ role_bullets.md   (Experience Bullets)
      └─ skills.md         (Skills Section)

Each prompt includes:
  • Context & Instructions
  • Critical Rules (no hallucination)
  • Input Data placeholders
  • JSON Output Schema
  • Examples
```

## Generation Modes

### Current (Phase B1)

```
┌─────────────────────────────────────┐
│       PROMPT-ONLY MODE              │
├─────────────────────────────────────┤
│ Resume Text + Job Analysis          │
│          ↓                          │
│    Prompt Template                  │
│          ↓                          │
│    Azure OpenAI                     │
│          ↓                          │
│  Generated Section                  │
└─────────────────────────────────────┘
```

### Future (Phase B2 - RAG)

```
┌─────────────────────────────────────┐
│          RAG MODE                   │
├─────────────────────────────────────┤
│ Job Analysis                        │
│     ↓                               │
│ Vector Search (Semantic Retrieval)  │
│     ↓                               │
│ Top-K Resume Chunks                 │
│     ↓                               │
│ Prompt Template + Retrieved Chunks  │
│     ↓                               │
│ Azure OpenAI                        │
│     ↓                               │
│ Generated Section + Provenance      │
└─────────────────────────────────────┘
```

## Security & Best Practices

### Implemented

✅ Environment-based configuration  
✅ No secrets in code  
✅ Input validation (Pydantic)  
✅ File type validation  
✅ File size limits  
✅ Structured logging  
✅ Error handling  
✅ Request tracing

### Future Enhancements

🔜 Authentication (JWT)  
🔜 Rate limiting  
🔜 User isolation  
🔜 Audit logging  
🔜 CORS configuration

---

**Architecture Status**: Phase B1 Complete ✅  
**Clean Architecture**: Fully implemented  
**Async**: 100% async operations  
**Testability**: High (dependency injection)  
**Maintainability**: High (clear separation of concerns)
