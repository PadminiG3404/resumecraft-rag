"""
Job description analysis API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.logging import get_logger
from app.domain.job import JobDescription, JobAnalysisStatus
from app.infra.db.repositories.job_repo import JobRepository
from app.services.job_analysis.analyzer import JobAnalyzer

logger = get_logger(__name__)
router = APIRouter()


class AnalyzeRequest(BaseModel):
    """Request model for job description analysis."""
    job_description: str
    user_id: str | None = None


class AnalysisResponse(BaseModel):
    """Response model for job analysis."""
    job_id: str
    analysis_id: str
    role: str
    seniority_level: str | None
    hard_skills: list[str]
    soft_skills: list[str]
    tools: list[str]
    technologies: list[str]
    must_have: list[str]
    nice_to_have: list[str]
    years_of_experience: int | None
    education_requirements: list[str]
    certifications: list[str]
    responsibilities: list[str]
    industry: str | None
    status: str


@router.post("/analyze", response_model=AnalysisResponse, status_code=status.HTTP_201_CREATED)
async def analyze_job_description(
    request: AnalyzeRequest,
    db: AsyncSession = Depends(get_db),
) -> AnalysisResponse:
    """
    Analyze a job description and extract structured requirements.
    
    Args:
        request: Job description text
        db: Database session
        
    Returns:
        AnalysisResponse: Extracted job analysis
    """
    try:
        job_repo = JobRepository(db)
        
        # Create job description entity
        job = JobDescription(
            raw_text=request.job_description,
            user_id=request.user_id,
            status=JobAnalysisStatus.PENDING,
        )
        
        # Save to database
        job = await job_repo.create_job_description(job)
        
        # Update status to analyzing
        await job_repo.update_job_status(job.id, JobAnalysisStatus.ANALYZING)
        
        # Analyze using LLM
        analyzer = JobAnalyzer()
        analysis = await analyzer.analyze(job)
        
        # Save analysis
        analysis = await job_repo.create_job_analysis(analysis)
        
        # Update status to completed
        await job_repo.update_job_status(job.id, JobAnalysisStatus.COMPLETED)
        
        logger.info(f"Job description analyzed: {job.id}")
        
        return AnalysisResponse(
            job_id=job.id,
            analysis_id=analysis.id,
            role=analysis.role,
            seniority_level=analysis.seniority_level,
            hard_skills=analysis.hard_skills,
            soft_skills=analysis.soft_skills,
            tools=analysis.tools,
            technologies=analysis.technologies,
            must_have=analysis.must_have,
            nice_to_have=analysis.nice_to_have,
            years_of_experience=analysis.years_of_experience,
            education_requirements=analysis.education_requirements,
            certifications=analysis.certifications,
            responsibilities=analysis.responsibilities,
            industry=analysis.industry,
            status=JobAnalysisStatus.COMPLETED.value,
        )
        
    except Exception as e:
        logger.error(f"Error analyzing job description: {e}")
        
        # Update status to error if job was created
        if 'job' in locals():
            await job_repo.update_job_status(job.id, JobAnalysisStatus.ERROR)
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze job description: {str(e)}"
        )


@router.get("/{job_id}/analysis", response_model=AnalysisResponse)
async def get_job_analysis(
    job_id: str,
    db: AsyncSession = Depends(get_db),
) -> AnalysisResponse:
    """
    Get job analysis by job ID.
    
    Args:
        job_id: Job description ID
        db: Database session
        
    Returns:
        AnalysisResponse: Job analysis
    """
    job_repo = JobRepository(db)
    
    job = await job_repo.get_job_by_id(job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job description not found: {job_id}"
        )
    
    analysis = await job_repo.get_analysis_by_job_id(job_id)
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis not found for job: {job_id}"
        )
    
    return AnalysisResponse(
        job_id=job.id,
        analysis_id=analysis.id,
        role=analysis.role,
        seniority_level=analysis.seniority_level,
        hard_skills=analysis.hard_skills,
        soft_skills=analysis.soft_skills,
        tools=analysis.tools,
        technologies=analysis.technologies,
        must_have=analysis.must_have,
        nice_to_have=analysis.nice_to_have,
        years_of_experience=analysis.years_of_experience,
        education_requirements=analysis.education_requirements,
        certifications=analysis.certifications,
        responsibilities=analysis.responsibilities,
        industry=analysis.industry,
        status=job.status.value,
    )
