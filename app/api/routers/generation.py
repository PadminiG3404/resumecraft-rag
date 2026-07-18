"""
Resume generation API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.logging import get_logger
from app.domain.generation import GenerationRun, GenerationMode, GenerationStatus, SectionType
from app.infra.db.repositories.resume_repo import ResumeRepository
from app.infra.db.repositories.job_repo import JobRepository
from app.infra.db.repositories.generation_repo import GenerationRepository
from app.infra.db.repositories.chunk_repo import ChunkRepository
from app.infra.vectorstore.base import VectorStoreFactory
from app.services.generation.orchestrator import GenerationOrchestrator
from app.services.retrieval.engine import RetrievalEngine, EmbeddingService
from app.infra.llm.openai_client import OpenAIClient

logger = get_logger(__name__)
router = APIRouter()


class GenerateRequest(BaseModel):
    """Request model for generation."""
    resume_id: str
    job_description_id: str
    mode: str = "prompt_only"
    model: str | None = None


class GeneratedSectionResponse(BaseModel):
    """Response model for generated section."""
    section_id: str
    section_type: str
    content: str
    confidence: str


class GenerationResponse(BaseModel):
    """Response model for generation."""
    generation_run_id: str
    status: str
    sections: list[GeneratedSectionResponse]


@router.post("/summary", response_model=GeneratedSectionResponse, status_code=status.HTTP_201_CREATED)
async def generate_summary(
    request: GenerateRequest,
    db: AsyncSession = Depends(get_db),
) -> GeneratedSectionResponse:
    """
    Generate professional summary section.
    
    Args:
        request: Generation request
        db: Database session
        
    Returns:
        GeneratedSectionResponse: Generated summary
    """
    try:
        # Validate inputs
        resume_repo = ResumeRepository(db)
        job_repo = JobRepository(db)
        gen_repo = GenerationRepository(db)
        
        resume = await resume_repo.get_by_id(request.resume_id)
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resume not found: {request.resume_id}"
            )
        
        job = await job_repo.get_job_by_id(request.job_description_id)
        if not job:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job description not found: {request.job_description_id}"
            )
        
        job_analysis = await job_repo.get_analysis_by_job_id(request.job_description_id)
        if not job_analysis:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job analysis not found for: {request.job_description_id}"
            )
        
        # Create generation run
        run = GenerationRun(
            resume_id=request.resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
        )
        run = await gen_repo.create_run(run)
        
        # Update status
        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)
        
        # Setup orchestrator with RAG if needed
        orchestrator = GenerationOrchestrator()
        if GenerationMode(request.mode) in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            chunk_repo = ChunkRepository(db)
            vector_store = VectorStoreFactory.create(
                store_type=settings.VECTOR_STORE_TYPE or "faiss",
                faiss_path=settings.FAISS_PATH,
                azure_endpoint=settings.AZURE_SEARCH_ENDPOINT,
                azure_api_key=settings.AZURE_SEARCH_API_KEY,
            )
            retrieval_engine = RetrievalEngine(vector_store)
            embedding_service = EmbeddingService(OpenAIClient())
            
            orchestrator.retrieval_engine = retrieval_engine
            orchestrator.embedding_service = embedding_service
            orchestrator.chunk_repo = chunk_repo
        
        # Generate summary
        section = await orchestrator.generate_summary(resume, job_analysis, run)
        
        # Save section
        section = await gen_repo.create_section(section)
        
        # Update run status
        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)
        
        logger.info(f"Summary generated successfully: {section.id}")
        
        return GeneratedSectionResponse(
            section_id=section.id,
            section_type=section.section_type.value,
            content=section.content,
            confidence=section.confidence_score.value,
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating summary: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(
                run.id,
                GenerationStatus.FAILED,
                str(e)
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate summary: {str(e)}"
        )


@router.post("/skills", response_model=GeneratedSectionResponse, status_code=status.HTTP_201_CREATED)
async def generate_skills(
    request: GenerateRequest,
    db: AsyncSession = Depends(get_db),
) -> GeneratedSectionResponse:
    """
    Generate skills section.
    
    Args:
        request: Generation request
        db: Database session
        
    Returns:
        GeneratedSectionResponse: Generated skills
    """
    try:
        # Validate inputs
        resume_repo = ResumeRepository(db)
        job_repo = JobRepository(db)
        gen_repo = GenerationRepository(db)
        
        resume = await resume_repo.get_by_id(request.resume_id)
        if not resume:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Resume not found: {request.resume_id}"
            )
        
        job_analysis = await job_repo.get_analysis_by_job_id(request.job_description_id)
        if not job_analysis:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job analysis not found"
            )
        
        # Create generation run
        run = GenerationRun(
            resume_id=request.resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
        )
        run = await gen_repo.create_run(run)
        
        # Update status
        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)
        
        # Setup orchestrator with RAG if needed
        orchestrator = GenerationOrchestrator()
        if GenerationMode(request.mode) in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            chunk_repo = ChunkRepository(db)
            vector_store = VectorStoreFactory.create(
                store_type=settings.VECTOR_STORE_TYPE or "faiss",
                faiss_path=settings.FAISS_PATH,
                azure_endpoint=settings.AZURE_SEARCH_ENDPOINT,
                azure_api_key=settings.AZURE_SEARCH_API_KEY,
            )
            retrieval_engine = RetrievalEngine(vector_store)
            embedding_service = EmbeddingService(OpenAIClient())
            
            orchestrator.retrieval_engine = retrieval_engine
            orchestrator.embedding_service = embedding_service
            orchestrator.chunk_repo = chunk_repo
        
        # Generate skills
        section = await orchestrator.generate_skills(resume, job_analysis, run)
        
        # Save section
        section = await gen_repo.create_section(section)
        
        # Update run status
        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)
        
        logger.info(f"Skills generated successfully: {section.id}")
        
        return GeneratedSectionResponse(
            section_id=section.id,
            section_type=section.section_type.value,
            content=section.content,
            confidence=section.confidence_score.value,
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating skills: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(run.id, GenerationStatus.FAILED, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate skills: {str(e)}"
        )


@router.get("/{run_id}", response_model=GenerationResponse)
async def get_generation_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
) -> GenerationResponse:
    """
    Get generation run details with all sections.
    
    Args:
        run_id: Generation run ID
        db: Database session
        
    Returns:
        GenerationResponse: Generation run with sections
    """
    gen_repo = GenerationRepository(db)
    
    run = await gen_repo.get_run_by_id(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Generation run not found: {run_id}"
        )
    
    sections = await gen_repo.get_sections_by_run_id(run_id)
    
    return GenerationResponse(
        generation_run_id=run.id,
        status=run.status.value,
        sections=[
            GeneratedSectionResponse(
                section_id=s.id,
                section_type=s.section_type.value,
                content=s.content,
                confidence=s.confidence_score.value,
            )
            for s in sections
        ],
    )
