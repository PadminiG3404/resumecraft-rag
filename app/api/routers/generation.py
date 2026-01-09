"""
Resume generation API endpoints.
"""
import io

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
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
from app.services.export.exporter import (
    ResumeExportService,
    ResumeExportData,
    ExportFormat,
    TemplateStyle,
)

logger = get_logger(__name__)
router = APIRouter()


class GenerateRequest(BaseModel):
    """Request model for generation."""
    resume_id: str
    job_description_id: str
    mode: str = "prompt_only"
    model: str | None = None
    export_format: str | None = None  # pdf or docx
    template_style: str | None = None  # classic, modern, minimal
    personal_info: dict | None = None


class MergedGenerateRequest(BaseModel):
    """Request for merged resume generation from multiple resumes."""
    job_description_id: str
    resume_ids: list[str]
    mode: str = "prompt_only"
    model: str | None = None
    export_format: str | None = None
    template_style: str | None = None
    personal_info: dict | None = None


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


@router.post("/experience-summary", response_model=GeneratedSectionResponse, status_code=status.HTTP_201_CREATED)
async def generate_experience(
    request: GenerateRequest,
    db: AsyncSession = Depends(get_db),
) -> GeneratedSectionResponse:
    """Generate experience/role bullet section (deprecated).

    Renamed to /generate/experience-summary to reflect combined role bullets output.
    """
    try:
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

        run = GenerationRun(
            resume_id=request.resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
        )
        run = await gen_repo.create_run(run)

        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)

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

        section = await orchestrator.generate_role_bullets(resume, job_analysis, run)
        section = await gen_repo.create_section(section)

        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)

        logger.info(f"Experience generated successfully: {section.id}")

        return GeneratedSectionResponse(
            section_id=section.id,
            section_type=section.section_type.value,
            content=section.content,
            confidence=section.confidence_score.value,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating experience: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(run.id, GenerationStatus.FAILED, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate experience: {str(e)}"
        )


@router.post("/role-bullets", response_model=GeneratedSectionResponse, status_code=status.HTTP_201_CREATED)
async def generate_role_bullets(
    request: GenerateRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate role-specific bullet points.
    
    Dedicated endpoint for generating tailored bullet points for work experience
    based on job requirements. Supports both prompt-only and RAG modes.
    Can optionally return a PDF/DOCX export instead of JSON.
    
    Args:
        request: Generation request with resume_id, job_description_id, mode
        db: Database session
        
    Returns:
        GeneratedSectionResponse | StreamingResponse
    """
    try:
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

        run = GenerationRun(
            resume_id=request.resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
        )
        run = await gen_repo.create_run(run)

        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)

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

        section = await orchestrator.generate_role_bullets(resume, job_analysis, run)
        section = await gen_repo.create_section(section)

        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)

        logger.info(f"Role bullets generated successfully: {section.id}")

        # Optional export to PDF/DOCX
        if request.export_format:
            try:
                export_format = ExportFormat(request.export_format.lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid export_format: {request.export_format}. Use 'pdf' or 'docx'",
                )

            try:
                template_style = TemplateStyle((request.template_style or "classic").lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid template_style: {request.template_style}. Use 'classic', 'modern', or 'minimal'",
                )

            personal_info = request.personal_info or {
                "name": "",
                "email": "",
                "phone": "",
                "location": "",
                "linkedin": "",
            }

            export_data = ResumeExportData(
                personal_info=personal_info,
                sections=[section],
                metadata={
                    "generation_run_id": run.id,
                    "generation_mode": run.mode.value,
                    "model": run.model_name,
                    "timestamp": run.created_at.isoformat() if run.created_at else None,
                    "avg_confidence": section.confidence_score.value,
                },
            )

            export_service = ResumeExportService()
            file_content = export_service.export_resume(
                data=export_data,
                format=export_format,
                template_style=template_style,
            )

            filename = export_service.get_filename(
                personal_info=personal_info,
                format=export_format,
            )

            media_type = (
                "application/pdf" if export_format == ExportFormat.PDF
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )

            return StreamingResponse(
                io.BytesIO(file_content),
                media_type=media_type,
                headers={"Content-Disposition": f"attachment; filename={filename}"},
            )

        # Default JSON response
        return GeneratedSectionResponse(
            section_id=section.id,
            section_type=section.section_type.value,
            content=section.content,
            confidence=section.confidence_score.value,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating role bullets: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(run.id, GenerationStatus.FAILED, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate role bullets: {str(e)}"
        )


@router.post("/merged-resume", response_model=GenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate_merged_resume(
    request: MergedGenerateRequest,
    db: AsyncSession = Depends(get_db),
) -> GenerationResponse:
    """Aggregate multiple resumes and generate a single tailored resume output.

    Applies RAG across all selected resumes, prompt engineering, and guardrails.
    """
    try:
        resume_repo = ResumeRepository(db)
        job_repo = JobRepository(db)
        gen_repo = GenerationRepository(db)
        chunk_repo = ChunkRepository(db)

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

        # Create generation run referencing the first resume for traceability
        primary_resume_id = request.resume_ids[0] if request.resume_ids else ""
        run = GenerationRun(
            resume_id=primary_resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
            metadata={"resume_ids": request.resume_ids},
        )
        run = await gen_repo.create_run(run)
        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)

        # Aggregate experiences
        from app.services.generation.aggregator import ResumeAggregator
        aggregator = ResumeAggregator(chunk_repo)
        canonical, aggregated_text = await aggregator.aggregate(request.resume_ids)

        # Setup orchestrator (RAG across multiple resumes)
        orchestrator = GenerationOrchestrator()
        if GenerationMode(request.mode) in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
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

        # Generate sections
        sections = []
        summary = await orchestrator.generate_summary(synthetic_resume, job_analysis, run)
        summary = await gen_repo.create_section(summary)
        sections.append(summary)

        skills = await orchestrator.generate_skills(synthetic_resume, job_analysis, run)
        skills = await gen_repo.create_section(skills)
        sections.append(skills)

        experience = await orchestrator.generate_role_bullets(synthetic_resume, job_analysis, run)
        experience = await gen_repo.create_section(experience)
        sections.append(experience)

        education = await orchestrator.generate_education(synthetic_resume, job_analysis, run)
        education = await gen_repo.create_section(education)
        sections.append(education)

        projects = await orchestrator.generate_projects(synthetic_resume, job_analysis, run)
        projects = await gen_repo.create_section(projects)
        sections.append(projects)

        certifications = await orchestrator.generate_certifications(synthetic_resume, job_analysis, run)
        certifications = await gen_repo.create_section(certifications)
        sections.append(certifications)

        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)

        # Optional export
        if request.export_format:
            try:
                export_format = ExportFormat(request.export_format.lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid export_format: {request.export_format}. Use 'pdf' or 'docx'",
                )
            try:
                template_style = TemplateStyle((request.template_style or "classic").lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid template_style: {request.template_style}. Use 'classic', 'modern', or 'minimal'",
                )
            personal_info = request.personal_info or {"name": "", "email": "", "phone": "", "location": "", "linkedin": ""}
            export_data = ResumeExportData(
                personal_info=personal_info,
                sections=sections,
                metadata={
                    "generation_run_id": run.id,
                    "generation_mode": run.mode.value,
                    "model": run.model_name,
                    "timestamp": run.created_at.isoformat() if run.created_at else None,
                },
            )
            export_service = ResumeExportService()
            file_content = export_service.export_resume(
                data=export_data,
                format=export_format,
                template_style=template_style,
            )
            filename = export_service.get_filename(personal_info=personal_info, format=export_format)
            media_type = ("application/pdf" if export_format == ExportFormat.PDF else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            return StreamingResponse(io.BytesIO(file_content), media_type=media_type, headers={"Content-Disposition": f"attachment; filename={filename}"})

        return GenerationResponse(
            generation_run_id=run.id,
            status=GenerationStatus.COMPLETED.value,
            sections=[
                GeneratedSectionResponse(
                    section_id=s.id,
                    section_type=s.section_type.value,
                    content=s.content,
                    confidence=s.confidence_score.value,
                ) for s in sections
            ],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating merged resume: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(run.id, GenerationStatus.FAILED, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate merged resume: {str(e)}"
        )


@router.post("/full-resume", response_model=GenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate_full_resume(
    request: GenerateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Generate summary, skills, and experience in one request.

    Supports prompt-only and RAG modes. Can optionally export PDF/DOCX with provided
    personal info header.
    """
    try:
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

        run = GenerationRun(
            resume_id=request.resume_id,
            job_description_id=request.job_description_id,
            mode=GenerationMode(request.mode),
            model_name=request.model or settings.DEFAULT_MODEL,
            status=GenerationStatus.PENDING,
            prompt_version="v1",
        )
        run = await gen_repo.create_run(run)

        await gen_repo.update_run_status(run.id, GenerationStatus.IN_PROGRESS)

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

        sections = []

        # Generate sections in order
        summary = await orchestrator.generate_summary(resume, job_analysis, run)
        summary = await gen_repo.create_section(summary)
        sections.append(summary)

        skills = await orchestrator.generate_skills(resume, job_analysis, run)
        skills = await gen_repo.create_section(skills)
        sections.append(skills)

        experience = await orchestrator.generate_role_bullets(resume, job_analysis, run)
        experience = await gen_repo.create_section(experience)
        sections.append(experience)

        education = await orchestrator.generate_education(resume, job_analysis, run)
        education = await gen_repo.create_section(education)
        sections.append(education)

        projects = await orchestrator.generate_projects(resume, job_analysis, run)
        projects = await gen_repo.create_section(projects)
        sections.append(projects)

        certifications = await orchestrator.generate_certifications(resume, job_analysis, run)
        certifications = await gen_repo.create_section(certifications)
        sections.append(certifications)

        await gen_repo.update_run_status(run.id, GenerationStatus.COMPLETED)

        # Optional export to PDF/DOCX
        if request.export_format:
            try:
                export_format = ExportFormat(request.export_format.lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid export_format: {request.export_format}. Use 'pdf' or 'docx'",
                )

            try:
                template_style = TemplateStyle((request.template_style or "classic").lower())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid template_style: {request.template_style}. Use 'classic', 'modern', or 'minimal'",
                )

            personal_info = request.personal_info or {
                "name": "",
                "email": "",
                "phone": "",
                "location": "",
                "linkedin": "",
            }

            export_data = ResumeExportData(
                personal_info=personal_info,
                sections=sections,
                metadata={
                    "generation_run_id": run.id,
                    "generation_mode": run.mode.value,
                    "model": run.model_name,
                    "timestamp": run.created_at.isoformat() if run.created_at else None,
                },
            )

            export_service = ResumeExportService()
            file_content = export_service.export_resume(
                data=export_data,
                format=export_format,
                template_style=template_style,
            )

            filename = export_service.get_filename(
                personal_info=personal_info,
                format=export_format,
            )

            media_type = (
                "application/pdf" if export_format == ExportFormat.PDF
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )

            return StreamingResponse(
                io.BytesIO(file_content),
                media_type=media_type,
                headers={"Content-Disposition": f"attachment; filename={filename}"},
            )

        # Default JSON response
        return GenerationResponse(
            generation_run_id=run.id,
            status=GenerationStatus.COMPLETED.value,
            sections=[
                GeneratedSectionResponse(
                    section_id=section.id,
                    section_type=section.section_type.value,
                    content=section.content,
                    confidence=section.confidence_score.value,
                )
                for section in sections
            ],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating full resume: {e}")
        if 'run' in locals():
            await gen_repo.update_run_status(run.id, GenerationStatus.FAILED, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate full resume: {str(e)}"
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
