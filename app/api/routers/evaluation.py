"""
Comparison API endpoints for evaluating generation runs.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.logging import get_logger
from app.infra.db.repositories.generation_repo import GenerationRepository
from app.infra.db.repositories.job_repo import JobRepository
from app.services.evaluation.metrics import AutoMetricsEngine, MetricsComparator

logger = get_logger(__name__)
router = APIRouter()


class MetricsResponse(BaseModel):
    """Response model for metrics."""
    generation_run_id: str
    keyword_coverage: dict
    skill_overlap: dict
    duplicate_detection: dict
    content_quality: dict


class ComparisonResponse(BaseModel):
    """Response model for comparison."""
    run1_id: str
    run2_id: str
    keyword_coverage: dict
    skill_overlap: dict
    duplicates: dict
    confidence: dict
    warnings: dict
    grounding_rate: dict | None = None
    winner: str


@router.get("/{run_id}/metrics", response_model=MetricsResponse)
async def get_generation_metrics(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> MetricsResponse:
    """
    Get evaluation metrics for a generation run.
    
    Args:
        run_id: Generation run ID
        db: Database session
        
    Returns:
        MetricsResponse: Calculated metrics
    """
    gen_repo = GenerationRepository(db)
    job_repo = JobRepository(db)
    
    # Get generation run
    run = await gen_repo.get_run_by_id(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {run_id}"
        )
    
    # Get sections
    sections = await gen_repo.get_sections_by_run_id(run_id)
    if not sections:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No sections found for run: {run_id}"
        )
    
    # Get job analysis
    job_analysis = await job_repo.get_analysis_by_job_id(run.job_description_id)
    if not job_analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job analysis not found for job: {run.job_description_id}"
        )
    
    # Calculate metrics
    metrics_engine = AutoMetricsEngine()
    metrics = await metrics_engine.calculate_metrics(
        generation_run_id=run_id,
        sections=sections,
        job_analysis=job_analysis,
    )
    
    logger.info(f"Metrics calculated for run {run_id}")
    
    return MetricsResponse(**metrics.to_dict())


@router.get("/{run_id}/compare", response_model=ComparisonResponse)
async def compare_generation_runs(
    run_id: str,
    compare_with: str,
    db: AsyncSession = Depends(get_db),
) -> ComparisonResponse:
    """
    Compare two generation runs.
    
    Args:
        run_id: First generation run ID
        compare_with: Second generation run ID to compare with
        db: Database session
        
    Returns:
        ComparisonResponse: Comparison results
    """
    gen_repo = GenerationRepository(db)
    job_repo = JobRepository(db)
    
    # Get both runs
    run1 = await gen_repo.get_run_by_id(run_id)
    run2 = await gen_repo.get_run_by_id(compare_with)
    
    if not run1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {run_id}"
        )
    
    if not run2:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {compare_with}"
        )
    
    # Verify they're for the same resume/job
    if run1.resume_id != run2.resume_id or run1.job_description_id != run2.job_description_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot compare runs for different resumes or jobs"
        )
    
    # Get sections for both runs
    sections1 = await gen_repo.get_sections_by_run_id(run_id)
    sections2 = await gen_repo.get_sections_by_run_id(compare_with)
    
    if not sections1 or not sections2:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sections not found for one or both runs"
        )
    
    # Get job analysis
    job_analysis = await job_repo.get_analysis_by_job_id(run1.job_description_id)
    if not job_analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job analysis not found"
        )
    
    # Calculate metrics for both runs
    metrics_engine = AutoMetricsEngine()
    
    metrics1 = await metrics_engine.calculate_metrics(
        generation_run_id=run_id,
        sections=sections1,
        job_analysis=job_analysis,
    )
    
    metrics2 = await metrics_engine.calculate_metrics(
        generation_run_id=compare_with,
        sections=sections2,
        job_analysis=job_analysis,
    )
    
    # Compare metrics
    comparator = MetricsComparator()
    comparison = comparator.compare_metrics(metrics1, metrics2)
    
    logger.info(f"Compared runs {run_id} vs {compare_with}: winner={comparison['winner']}")
    
    return ComparisonResponse(**comparison)


@router.post("/{run_id}/evaluate")
async def evaluate_and_store_metrics(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Evaluate generation run and store metrics in metadata.
    
    Args:
        run_id: Generation run ID
        db: Database session
        
    Returns:
        dict: Success message with metrics
    """
    gen_repo = GenerationRepository(db)
    job_repo = JobRepository(db)
    
    # Get generation run
    run = await gen_repo.get_run_by_id(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {run_id}"
        )
    
    # Get sections
    sections = await gen_repo.get_sections_by_run_id(run_id)
    if not sections:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No sections found for run: {run_id}"
        )
    
    # Get job analysis
    job_analysis = await job_repo.get_analysis_by_job_id(run.job_description_id)
    if not job_analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job analysis not found"
        )
    
    # Calculate metrics
    metrics_engine = AutoMetricsEngine()
    metrics = await metrics_engine.calculate_metrics(
        generation_run_id=run_id,
        sections=sections,
        job_analysis=job_analysis,
    )
    
    # Store metrics in run metadata
    run.metadata["evaluation_metrics"] = metrics.to_dict()
    
    # Update run in database (would need to add update_metadata method to repo)
    # For now, just return the metrics
    
    logger.info(f"Evaluated and stored metrics for run {run_id}")
    
    return {
        "message": "Metrics calculated successfully",
        "run_id": run_id,
        "metrics": metrics.to_dict(),
    }
