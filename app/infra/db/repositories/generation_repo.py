"""
Repository for Generation data access.
"""
from typing import Optional
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.generation import (
    GenerationRun,
    GeneratedSection,
    GenerationStatus,
    ConfidenceScore
)
from app.infra.db.models.generation import GenerationRunModel, GeneratedSectionModel
from app.core.logging import get_logger

logger = get_logger(__name__)


class GenerationRepository:
    """
    Repository for Generation entities.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_run(self, run: GenerationRun) -> GenerationRun:
        """
        Create a new generation run.
        
        Args:
            run: GenerationRun domain entity
            
        Returns:
            GenerationRun: Created run
        """
        model = GenerationRunModel(
            id=run.id,
            resume_id=run.resume_id,
            job_description_id=run.job_description_id,
            mode=run.mode,
            model_name=run.model_name,
            status=run.status,
            prompt_version=run.prompt_version,
            error_message=run.error_message,
            metadata=run.metadata,
            completed_at=run.completed_at,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created generation run: {model.id}")
        return self._run_to_domain(model)
    
    async def create_section(self, section: GeneratedSection) -> GeneratedSection:
        """
        Create a generated section.
        
        Args:
            section: GeneratedSection domain entity
            
        Returns:
            GeneratedSection: Created section
        """
        model = GeneratedSectionModel(
            id=section.id,
            generation_run_id=section.generation_run_id,
            section_type=section.section_type,
            content=section.content,
            confidence_score=section.confidence_score,
            source_chunks=section.source_chunks,
            metadata=section.metadata,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created generated section: {model.id} ({section.section_type})")
        return self._section_to_domain(model)
    
    async def get_run_by_id(self, run_id: str) -> Optional[GenerationRun]:
        """
        Get generation run by ID.
        
        Args:
            run_id: Run ID
            
        Returns:
            Optional[GenerationRun]: Run if found
        """
        stmt = select(GenerationRunModel).where(GenerationRunModel.id == run_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._run_to_domain(model) if model else None
    
    async def get_sections_by_run_id(self, run_id: str) -> list[GeneratedSection]:
        """
        Get all sections for a generation run.
        
        Args:
            run_id: Run ID
            
        Returns:
            list[GeneratedSection]: List of sections
        """
        stmt = select(GeneratedSectionModel).where(
            GeneratedSectionModel.generation_run_id == run_id
        )
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        
        return [self._section_to_domain(m) for m in models]
    
    async def get_section_by_id(self, section_id: str) -> Optional[GeneratedSection]:
        """
        Get section by ID.
        
        Args:
            section_id: Section ID
            
        Returns:
            Optional[GeneratedSection]: Section if found
        """
        stmt = select(GeneratedSectionModel).where(GeneratedSectionModel.id == section_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._section_to_domain(model) if model else None
    
    async def update_run_status(
        self,
        run_id: str,
        status: GenerationStatus,
        error_message: Optional[str] = None
    ) -> Optional[GenerationRun]:
        """
        Update generation run status.
        
        Args:
            run_id: Run ID
            status: New status
            error_message: Optional error message
            
        Returns:
            Optional[GenerationRun]: Updated run if found
        """
        stmt = select(GenerationRunModel).where(GenerationRunModel.id == run_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.status = status
            if error_message:
                model.error_message = error_message
            if status == GenerationStatus.COMPLETED:
                model.completed_at = datetime.utcnow()
            
            await self.session.commit()
            await self.session.refresh(model)
            logger.info(f"Updated run {run_id} status to {status}")
            
            return self._run_to_domain(model)
        
        return None
    
    def _run_to_domain(self, model: GenerationRunModel) -> GenerationRun:
        """Convert ORM model to domain entity."""
        return GenerationRun(
            id=model.id,
            resume_id=model.resume_id,
            job_description_id=model.job_description_id,
            mode=model.mode,
            model_name=model.model_name,
            status=model.status,
            prompt_version=model.prompt_version,
            error_message=model.error_message,
            metadata=model.metadata,
            created_at=model.created_at,
            updated_at=model.updated_at,
            completed_at=model.completed_at,
        )
    
    def _section_to_domain(self, model: GeneratedSectionModel) -> GeneratedSection:
        """Convert ORM model to domain entity."""
        return GeneratedSection(
            id=model.id,
            generation_run_id=model.generation_run_id,
            section_type=model.section_type,
            content=model.content,
            confidence_score=model.confidence_score,
            source_chunks=model.source_chunks,
            metadata=model.metadata,
            created_at=model.created_at,
        )
