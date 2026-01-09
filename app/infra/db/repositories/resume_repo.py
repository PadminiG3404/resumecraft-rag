"""
Repository for Resume data access.
"""
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.resume import Resume, ResumeStatus
from app.infra.db.models.resume import ResumeModel
from app.core.logging import get_logger

logger = get_logger(__name__)


class ResumeRepository:
    """
    Repository for Resume entity data access.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, resume: Resume) -> Resume:
        """
        Create a new resume record.
        
        Args:
            resume: Resume domain entity
            
        Returns:
            Resume: Created resume with ID
        """
        model = ResumeModel(
            id=resume.id,
            user_id=resume.user_id,
            filename=resume.filename,
            file_path=resume.file_path,
            file_size=resume.file_size,
            file_type=resume.file_type,
            status=resume.status,
            parsed_text=resume.parsed_text,
            metadata=resume.metadata,
            error_message=resume.error_message,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created resume: {model.id}")
        return self._to_domain(model)
    
    async def get_by_id(self, resume_id: str) -> Optional[Resume]:
        """
        Get resume by ID.
        
        Args:
            resume_id: Resume ID
            
        Returns:
            Optional[Resume]: Resume if found, None otherwise
        """
        stmt = select(ResumeModel).where(ResumeModel.id == resume_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._to_domain(model) if model else None
    
    async def update_status(
        self,
        resume_id: str,
        status: ResumeStatus,
        error_message: Optional[str] = None
    ) -> Optional[Resume]:
        """
        Update resume status.
        
        Args:
            resume_id: Resume ID
            status: New status
            error_message: Optional error message
            
        Returns:
            Optional[Resume]: Updated resume if found
        """
        stmt = select(ResumeModel).where(ResumeModel.id == resume_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.status = status
            if error_message:
                model.error_message = error_message
            
            await self.session.commit()
            await self.session.refresh(model)
            logger.info(f"Updated resume {resume_id} status to {status}")
            
            return self._to_domain(model)
        
        return None
    
    async def update_parsed_text(self, resume_id: str, parsed_text: str) -> Optional[Resume]:
        """
        Update resume parsed text.
        
        Args:
            resume_id: Resume ID
            parsed_text: Parsed resume text
            
        Returns:
            Optional[Resume]: Updated resume if found
        """
        stmt = select(ResumeModel).where(ResumeModel.id == resume_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.parsed_text = parsed_text
            model.status = ResumeStatus.PARSED
            
            await self.session.commit()
            await self.session.refresh(model)
            logger.info(f"Updated resume {resume_id} parsed text")
            
            return self._to_domain(model)
        
        return None
    
    def _to_domain(self, model: ResumeModel) -> Resume:
        """
        Convert ORM model to domain entity.
        
        Args:
            model: ResumeModel instance
            
        Returns:
            Resume: Domain entity
        """
        return Resume(
            id=model.id,
            user_id=model.user_id,
            filename=model.filename,
            file_path=model.file_path,
            file_size=model.file_size,
            file_type=model.file_type,
            status=model.status,
            parsed_text=model.parsed_text,
            metadata=model.metadata,
            error_message=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
