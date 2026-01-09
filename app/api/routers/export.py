"""
Resume export API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
import io

from app.api.dependencies import get_db
from app.core.logging import get_logger
from app.infra.db.repositories.generation_repo import GenerationRepository
from app.infra.db.repositories.resume_repo import ResumeRepository
from app.services.export.exporter import (
    ResumeExportService,
    ResumeExportData,
    ExportFormat,
    TemplateStyle,
)

logger = get_logger(__name__)
router = APIRouter()


class ExportRequest(BaseModel):
    """Request model for export."""
    generation_run_id: str
    format: str = "pdf"  # pdf or docx
    template_style: str = "classic"  # classic, modern, or minimal
    personal_info: dict = {
        "name": "",
        "email": "",
        "phone": "",
        "location": "",
        "linkedin": "",
    }


@router.post("/export")
async def export_resume(
    request: ExportRequest,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    Export generated resume to PDF or DOCX.
    
    Args:
        request: Export request with format and personal info
        db: Database session
        
    Returns:
        StreamingResponse: File download
    """
    try:
        # Validate format
        try:
            export_format = ExportFormat(request.format.lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid format: {request.format}. Use 'pdf' or 'docx'"
            )
        
        # Validate template style
        try:
            template_style = TemplateStyle(request.template_style.lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid template: {request.template_style}. Use 'classic', 'modern', or 'minimal'"
            )
        
        # Get generation run
        gen_repo = GenerationRepository(db)
        run = await gen_repo.get_run_by_id(request.generation_run_id)
        
        if not run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Generation run not found: {request.generation_run_id}"
            )
        
        # Get sections
        sections = await gen_repo.get_sections_by_run_id(request.generation_run_id)
        
        if not sections:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No sections found for run: {request.generation_run_id}"
            )
        
        # Prepare export data
        export_data = ResumeExportData(
            personal_info=request.personal_info,
            sections=sections,
            metadata={
                "generation_run_id": request.generation_run_id,
                "generation_mode": run.mode.value,
                "model": run.model_name,
                "timestamp": run.created_at.isoformat() if run.created_at else None,
                "avg_confidence": "N/A",  # Could calculate from sections
                "grounding_rate": "N/A",  # Could extract from metadata
            },
        )
        
        # Export resume
        export_service = ResumeExportService()
        file_content = export_service.export_resume(
            data=export_data,
            format=export_format,
            template_style=template_style,
        )
        
        # Generate filename
        filename = export_service.get_filename(
            personal_info=request.personal_info,
            format=export_format,
        )
        
        # Return file
        media_type = (
            "application/pdf" if export_format == ExportFormat.PDF
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        
        logger.info(f"Exported resume: {filename} ({export_format.value})")
        
        return StreamingResponse(
            io.BytesIO(file_content),
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Export error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export resume: {str(e)}"
        )


@router.get("/templates")
async def list_templates() -> dict:
    """
    List available export templates.
    
    Returns:
        dict: Available templates and formats
    """
    return {
        "formats": ["pdf", "docx"],
        "templates": [
            {
                "name": "classic",
                "description": "Simple, single column format - Maximum ATS compatibility",
                "recommended_for": "Most job applications",
            },
            {
                "name": "modern",
                "description": "Clean with subtle styling - Good balance of style and ATS",
                "recommended_for": "Tech and creative roles",
            },
            {
                "name": "minimal",
                "description": "Extremely simple - Ultra-safe for ATS systems",
                "recommended_for": "Conservative industries (finance, government)",
            },
        ],
    }
