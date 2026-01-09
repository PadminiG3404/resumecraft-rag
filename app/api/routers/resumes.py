"""
Resume management API endpoints.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db
from app.core.logging import get_logger
from app.domain.resume import ResumeStatus
from app.infra.db.repositories.resume_repo import ResumeRepository
from app.infra.db.repositories.chunk_repo import ChunkRepository
from app.services.ingestion.upload_service import UploadService
from app.services.ingestion.index_service import ResumeIndexingService

logger = get_logger(__name__)
router = APIRouter()


class ResumeUploadResponse(BaseModel):
    """Response model for resume upload."""
    resume_id: str
    filename: str
    status: str
    message: str


class ResumeDetailResponse(BaseModel):
    """Response model for resume details."""
    resume_id: str
    filename: str
    file_type: str
    file_size: int
    status: str
    created_at: str
    parsed_text: str | None = None


class ResumeIndexRequest(BaseModel):
    """Request model for resume indexing."""
    resume_id: str
    force_reindex: bool = False
    vector_store: str | None = None


class ResumeIndexResponse(BaseModel):
    """Response model for resume indexing pipeline."""
    resume_id: str
    status: str
    chunks_indexed: int
    embeddings_indexed: int
    message: str


class ResumeIndexBatchRequest(BaseModel):
    """Batch indexing request for multiple resumes."""
    resume_ids: list[str]
    force_reindex: bool = False
    vector_store: str | None = None


class ResumeIndexBatchResponse(BaseModel):
    """Batch indexing response summarizing results."""
    total_indexed: int
    total_embeddings: int
    results: list[ResumeIndexResponse]


@router.post("/upload", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: Annotated[UploadFile, File(description="Resume file (PDF or DOCX)")],
    db: AsyncSession = Depends(get_db),
    user_id: str | None = None,
) -> ResumeUploadResponse:
    """
    Upload a resume file.
    
    Args:
        file: Uploaded file
        db: Database session
        user_id: Optional user identifier
        
    Returns:
        ResumeUploadResponse: Upload result with resume ID
    """
    try:
        # Get file size
        content = await file.read()
        file_size = len(content)
        await file.seek(0)
        
        # Save file using upload service
        upload_service = UploadService()
        resume = await upload_service.save_file(
            file.file,
            file.filename or "unknown",
            file_size,
            user_id
        )
        
        # Save to database
        resume_repo = ResumeRepository(db)
        saved_resume = await resume_repo.create(resume)
        
        logger.info(f"Resume uploaded successfully: {saved_resume.id}")
        
        return ResumeUploadResponse(
            resume_id=saved_resume.id,
            filename=saved_resume.filename,
            status=saved_resume.status.value,
            message="Resume uploaded successfully"
        )
        
    except Exception as e:
        logger.error(f"Error uploading resume: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload resume: {str(e)}"
        )


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
async def get_resume(
    resume_id: str,
    db: AsyncSession = Depends(get_db),
) -> ResumeDetailResponse:
    """
    Get resume details by ID.
    
    Args:
        resume_id: Resume ID
        db: Database session
        
    Returns:
        ResumeDetailResponse: Resume details
    """
    resume_repo = ResumeRepository(db)
    resume = await resume_repo.get_by_id(resume_id)
    
    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Resume not found: {resume_id}"
        )
    
    return ResumeDetailResponse(
        resume_id=resume.id,
        filename=resume.filename,
        file_type=resume.file_type,
        file_size=resume.file_size,
        status=resume.status.value,
        created_at=resume.created_at.isoformat(),
        parsed_text=resume.parsed_text,
    )


@router.post("/index", response_model=ResumeIndexResponse)
async def index_resume(
    request: ResumeIndexRequest,
    db: AsyncSession = Depends(get_db),
) -> ResumeIndexResponse:
    """Chunk, embed, and index a resume for RAG workflows."""
    resume_repo = ResumeRepository(db)
    chunk_repo = ChunkRepository(db)

    resume = await resume_repo.get_by_id(request.resume_id)
    if not resume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Resume not found: {request.resume_id}",
        )

    indexing_service = ResumeIndexingService(
        chunk_repo=chunk_repo,
        vector_store_type=request.vector_store,
    )

    try:
        result = await indexing_service.index_resume(
            resume,
            force_reindex=request.force_reindex,
        )

        if result.get("parsed_text"):
            await resume_repo.update_parsed_text(resume.id, result["parsed_text"])

        await resume_repo.update_status(resume.id, ResumeStatus.INDEXED)

        return ResumeIndexResponse(
            resume_id=resume.id,
            status=ResumeStatus.INDEXED.value,
            chunks_indexed=result["chunks_created"],
            embeddings_indexed=result["embeddings_upserted"],
            message="Resume indexed successfully",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Resume indexing failed: {exc}")
        await resume_repo.update_status(resume.id, ResumeStatus.ERROR, str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index resume: {exc}",
        )
    finally:
        await indexing_service.vector_store.close()


@router.post("/index-batch", response_model=ResumeIndexBatchResponse)
async def index_resumes_batch(
    request: ResumeIndexBatchRequest,
    db: AsyncSession = Depends(get_db),
) -> ResumeIndexBatchResponse:
    """Chunk, embed, and index multiple resumes for RAG workflows."""
    resume_repo = ResumeRepository(db)
    chunk_repo = ChunkRepository(db)

    results: list[ResumeIndexResponse] = []
    total_chunks = 0
    total_embeddings = 0

    for rid in request.resume_ids:
        resume = await resume_repo.get_by_id(rid)
        if not resume:
            logger.warning(f"Skipping missing resume: {rid}")
            continue

        indexing_service = ResumeIndexingService(
            chunk_repo=chunk_repo,
            vector_store_type=request.vector_store,
        )
        try:
            result = await indexing_service.index_resume(
                resume,
                force_reindex=request.force_reindex,
            )
            if result.get("parsed_text"):
                await resume_repo.update_parsed_text(resume.id, result["parsed_text"])
            await resume_repo.update_status(resume.id, ResumeStatus.INDEXED)
            total_chunks += result["chunks_created"]
            total_embeddings += result["embeddings_upserted"]
            results.append(
                ResumeIndexResponse(
                    resume_id=resume.id,
                    status=ResumeStatus.INDEXED.value,
                    chunks_indexed=result["chunks_created"],
                    embeddings_indexed=result["embeddings_upserted"],
                    message="Resume indexed successfully",
                )
            )
        except Exception as exc:
            logger.error(f"Resume indexing failed for {rid}: {exc}")
            await resume_repo.update_status(resume.id, ResumeStatus.ERROR, str(exc))
        finally:
            await indexing_service.vector_store.close()

    return ResumeIndexBatchResponse(
        total_indexed=total_chunks,
        total_embeddings=total_embeddings,
        results=results,
    )
