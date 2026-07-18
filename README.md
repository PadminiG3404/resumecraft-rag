# RESUMECRAFT-RAG

An AI-powered resume tailoring system that takes one or more resumes plus a job description and produces a grounded, ATS-safe resume with section-aware guardrails, RAG retrieval, and live PDF/DOCX export.

## Highlights

- Multi-resume upload with batch indexing and RAG retrieval
- Job description analysis to extract role, skills, and priorities
- Section-aware guardrails: summary (4–6 sentences), experience bullets (recent 3–5 / older 1–3), projects (max 4, 3 bullets each), certifications (max 5, no low relevance)
- PDF/DOCX export with live PDF preview in Streamlit
- Prompt versioning for summary, skills, experience, projects, certifications, education
- Safe defaults and None-guarded export pipeline

## Tech Stack

- Backend: FastAPI (async), Python 3.11+
- UI: Streamlit (live PDF preview)
- LLM: OpenAI GPT-4o / GPT-4o-mini (pluggable)
- Retrieval: FAISS (local)
- Export: ReportLab (PDF), python-docx (DOCX)

## Quick Start

1. Clone & install

```bash
python -m venv venv
./venv/Scripts/activate      # Windows
pip install -r requirements.txt
```

If the existing `venv` points to a missing Python install, use the system Python that is available on your machine instead:

```powershell
C:\Users\USER\AppData\Local\Programs\Python\Python314\python.exe -m pip install streamlit requests
```

That is enough to run the Streamlit website UI. If you want the full backend stack, install the rest of the project dependencies in a compatible Python environment.

2. Configure environment (.env)

```bash
OPENAI_API_KEY=your-key
OPENAI_API_BASE=https://api.openai.com/v1
GPT4O_DEPLOYMENT=gpt-4o
GPT4O_MINI_DEPLOYMENT=gpt-4o-mini
EMBEDDING_DEPLOYMENT=text-embedding-3-large
# Optional: DATABASE_URL (defaults to local db)
```

3. Run backend API (FastAPI)

```bash
uvicorn app.main:app --reload --port 8000
# Swagger: http://localhost:8000/docs
```

4. Run Streamlit UI (resume builder)

```bash
streamlit run streamlit_app/app.py
# UI served at http://localhost:8501 (default)
```

### Windows run sequence

Use these commands when you want to start the app on Windows:

```powershell
cd "e:\Padmini Works\Projects\ResumeProject"

# Start the website UI
C:\Users\USER\AppData\Local\Programs\Python\Python314\python.exe -m streamlit run streamlit_app/app.py

# Optional: start the backend API in a second terminal
C:\Users\USER\AppData\Local\Programs\Python\Python314\python.exe -m uvicorn app.main:app --reload --port 8000
```

If Streamlit shows the onboarding email prompt, press Enter to skip it. The UI will open at `http://localhost:8501`.

### Notes for future runs

- The repo includes a `venv/`, but if it was created on another machine its internal Python path may be stale.
- If that happens, recreate the environment or use the system Python shown above.
- The UI only needs `streamlit` and `requests` to launch, but the backend may require the full dependency set from `requirements.txt`.

## How It Works (UI)

1. Upload one or more resumes (PDF/DOCX) → index for RAG
2. Paste a job description → analyze role/skills
3. Configure generation (prompt-only or RAG modes)
4. Generate full resume or role bullets; export to PDF/DOCX
5. View live PDF preview (if PDF) and download

## Key Features

- **Guardrails**: Section-specific limits and relevance filtering
- **Multi-resume merge**: Select multiple resumes for RAG and merged output
- **Prompt versioning**: All prompts stored under `prompts/v1/`
- **Export safety**: None-guards in exporter to prevent crashes on missing sections
- **UI polish**: Download + live preview for PDFs

## Project Structure

```
app/                # FastAPI backend (api, services, infra, domain)
prompts/            # Versioned prompt templates (summary, skills, experience, projects, certs, education)
streamlit_app/      # Streamlit frontend (app.py)
tests/              # Tests
storage/            # Uploaded blobs (gitignored)
test_data/          # Sample test inputs
requirements.txt    # Python dependencies
pyproject.toml      # Project config/metadata
.env                # Local environment variables (not committed)
.gitignore          # Ignore rules
```

## Environment Variables (core)

| Variable              | Required | Description                                 |
| --------------------- | -------- | ------------------------------------------- |
| OPENAI_API_KEY        | Yes      | OpenAI API key                              |
| OPENAI_API_BASE       | Yes      | OpenAI API base URL                         |
| GPT4O_DEPLOYMENT      | Yes      | GPT-4o model name/deployment                |
| GPT4O_MINI_DEPLOYMENT | Yes      | GPT-4o-mini model name/deployment           |
| EMBEDDING_DEPLOYMENT  | Yes      | Embedding model name                        |
| DATABASE_URL          | No       | Optional DB URL (defaults to local db file) |

## Running Tests

```bash
pytest
```

## Notes for Deployment

- Ensure `.env` is set with valid LLM keys
- Keep `storage/` and local databases out of version control (already gitignored)
- Streamlit UI can run separately from the API; set `RESUME_API_BASE` env var in Streamlit if the API is remote

## Status

Production-ready resume tailoring with RAG, guardrails, and live PDF export.

For issues or questions:

1. Check the [TESTING_GUIDE.md](TESTING_GUIDE.md)
2. Review API docs at http://localhost:8000/docs
3. Check server logs for detailed error messages
