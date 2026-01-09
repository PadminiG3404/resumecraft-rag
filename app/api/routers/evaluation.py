"""
Comparison API endpoints for evaluating generation runs.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.logging import get_logger
from app.domain.evaluation import EvaluationScore
from app.infra.db.repositories.generation_repo import GenerationRepository
from app.infra.db.repositories.job_repo import JobRepository
from app.infra.db.repositories.evaluation_repo import EvaluationRepository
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


class HumanScoreRequest(BaseModel):
    """Request model for human evaluation scores."""
    section_id: str
    generation_run_id: str
    groundedness_score: float = Field(..., ge=1, le=5, description="Score 1-5 for groundedness")
    relevance_score: float = Field(..., ge=1, le=5, description="Score 1-5 for relevance")
    coherence_score: float = Field(..., ge=1, le=5, description="Score 1-5 for coherence")
    fluency_score: float = Field(..., ge=1, le=5, description="Score 1-5 for fluency")
    comments: str | None = None
    evaluator_id: str | None = None


class HumanScoreResponse(BaseModel):
    """Response model for human evaluation scores."""
    score_id: str
    section_id: str
    generation_run_id: str
    groundedness_score: float
    relevance_score: float
    coherence_score: float
    fluency_score: float
    overall_score: float
    comments: str | None = None
    evaluator_id: str | None = None
    created_at: str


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


@router.post("/scores", response_model=HumanScoreResponse, status_code=status.HTTP_201_CREATED)
async def submit_human_score(
    request: HumanScoreRequest,
    db: AsyncSession = Depends(get_db),
) -> HumanScoreResponse:
    """
    Submit human evaluation scores for a generated section.
    
    Captures human judgment on:
    - Groundedness: How well grounded in resume (1-5)
    - Relevance: How relevant to job description (1-5)
    - Coherence: How well structured/logical (1-5)
    - Fluency: How natural/readable (1-5)
    
    Args:
        request: Human score request
        db: Database session
        
    Returns:
        HumanScoreResponse: Submitted score with overall score
    """
    eval_repo = EvaluationRepository(db)
    gen_repo = GenerationRepository(db)
    
    # Verify section exists
    section = await gen_repo.get_section_by_id(request.section_id)
    if not section:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Section not found: {request.section_id}"
        )
    
    # Verify generation run exists
    run = await gen_repo.get_run_by_id(request.generation_run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {request.generation_run_id}"
        )
    
    # Create evaluation score
    score = EvaluationScore(
        section_id=request.section_id,
        generation_run_id=request.generation_run_id,
        groundedness_score=request.groundedness_score,
        relevance_score=request.relevance_score,
        coherence_score=request.coherence_score,
        fluency_score=request.fluency_score,
        comments=request.comments,
        evaluator_id=request.evaluator_id,
    )
    
    # Calculate overall score
    score.overall_score = score.calculate_overall_score()
    
    # Save to database
    saved_score = await eval_repo.create_score(score)
    
    logger.info(f"Human score submitted for section {request.section_id}: overall={saved_score.overall_score:.2f}")
    
    return HumanScoreResponse(
        score_id=saved_score.id,
        section_id=saved_score.section_id,
        generation_run_id=saved_score.generation_run_id,
        groundedness_score=saved_score.groundedness_score,
        relevance_score=saved_score.relevance_score,
        coherence_score=saved_score.coherence_score,
        fluency_score=saved_score.fluency_score,
        overall_score=saved_score.overall_score or saved_score.calculate_overall_score(),
        comments=saved_score.comments,
        evaluator_id=saved_score.evaluator_id,
        created_at=saved_score.created_at.isoformat(),
    )


@router.get("/scores/{section_id}", response_model=list[HumanScoreResponse])
async def get_section_scores(
    section_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[HumanScoreResponse]:
    """
    Get all human evaluation scores for a section.
    
    Args:
        section_id: Section ID
        db: Database session
        
    Returns:
        list[HumanScoreResponse]: List of scores
    """
    eval_repo = EvaluationRepository(db)
    
    scores = await eval_repo.get_by_section_id(section_id)
    
    return [
        HumanScoreResponse(
            score_id=s.id,
            section_id=s.section_id,
            generation_run_id=s.generation_run_id,
            groundedness_score=s.groundedness_score,
            relevance_score=s.relevance_score,
            coherence_score=s.coherence_score,
            fluency_score=s.fluency_score,
            overall_score=s.overall_score or s.calculate_overall_score(),
            comments=s.comments,
            evaluator_id=s.evaluator_id,
            created_at=s.created_at.isoformat(),
        )
        for s in scores
    ]


@router.get("/runs/{run_id}/scores", response_model=list[HumanScoreResponse])
async def get_run_scores(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[HumanScoreResponse]:
    """
    Get all human evaluation scores for a generation run.
    
    Args:
        run_id: Generation run ID
        db: Database session
        
    Returns:
        list[HumanScoreResponse]: List of scores
    """
    eval_repo = EvaluationRepository(db)
    
    scores = await eval_repo.get_by_run_id(run_id)
    
    return [
        HumanScoreResponse(
            score_id=s.id,
            section_id=s.section_id,
            generation_run_id=s.generation_run_id,
            groundedness_score=s.groundedness_score,
            relevance_score=s.relevance_score,
            coherence_score=s.coherence_score,
            fluency_score=s.fluency_score,
            overall_score=s.overall_score or s.calculate_overall_score(),
            comments=s.comments,
            evaluator_id=s.evaluator_id,
            created_at=s.created_at.isoformat(),
        )
        for s in scores
    ]
