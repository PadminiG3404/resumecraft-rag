"""
FastAPI application entry point for Resume Builder backend.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import setup_logging
from app.api.routers import resumes, jobs, generation, evaluation, export

# Setup logging
setup_logging()

# Initialize FastAPI app
app = FastAPI(
    title="Resume Builder API",
    description="LLM+RAG based Resume Builder Backend",
    version="1.0.0",
    docs_url="/docs" if settings.ENV == "dev" else None,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.ENV == "dev" else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(resumes.router, prefix="/resumes", tags=["resumes"])
app.include_router(jobs.router, prefix="/job-descriptions", tags=["jobs"])
app.include_router(generation.router, prefix="/generate", tags=["generation"])
app.include_router(evaluation.router, prefix="/generation-runs", tags=["evaluation"])
app.include_router(export.router, prefix="/export", tags=["export"])


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "resume-builder-api"}


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Resume Builder API",
        "version": "1.0.0",
        "docs": "/docs" if settings.ENV == "dev" else "disabled"
    }
