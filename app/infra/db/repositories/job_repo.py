"""
Repository for Job Description data access.
"""
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.job import JobDescription, JobAnalysis, JobAnalysisStatus
from app.infra.db.models.job import JobDescriptionModel, JobAnalysisModel
from app.core.logging import get_logger

logger = get_logger(__name__)


class JobRepository:
    """
    Repository for Job Description and Analysis entities.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_job_description(self, job: JobDescription) -> JobDescription:
        """
        Create a new job description record.
        
        Args:
            job: JobDescription domain entity
            
        Returns:
            JobDescription: Created job description
        """
        model = JobDescriptionModel(
            id=job.id,
            user_id=job.user_id,
            raw_text=job.raw_text,
            company=job.company,
            role=job.role,
            status=job.status,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created job description: {model.id}")
        return self._job_to_domain(model)
    
    async def create_job_analysis(self, analysis: JobAnalysis) -> JobAnalysis:
        """
        Create a new job analysis record.
        
        Args:
            analysis: JobAnalysis domain entity
            
        Returns:
            JobAnalysis: Created job analysis
        """
        model = JobAnalysisModel(
            id=analysis.id,
            job_description_id=analysis.job_description_id,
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
            metadata=analysis.metadata,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created job analysis: {model.id}")
        return self._analysis_to_domain(model)
    
    async def get_job_by_id(self, job_id: str) -> Optional[JobDescription]:
        """
        Get job description by ID.
        
        Args:
            job_id: Job description ID
            
        Returns:
            Optional[JobDescription]: Job if found
        """
        stmt = select(JobDescriptionModel).where(JobDescriptionModel.id == job_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._job_to_domain(model) if model else None
    
    async def get_analysis_by_job_id(self, job_id: str) -> Optional[JobAnalysis]:
        """
        Get job analysis by job description ID.
        
        Args:
            job_id: Job description ID
            
        Returns:
            Optional[JobAnalysis]: Analysis if found
        """
        stmt = select(JobAnalysisModel).where(
            JobAnalysisModel.job_description_id == job_id
        )
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        return self._analysis_to_domain(model) if model else None
    
    async def update_job_status(
        self,
        job_id: str,
        status: JobAnalysisStatus
    ) -> Optional[JobDescription]:
        """
        Update job description status.
        
        Args:
            job_id: Job description ID
            status: New status
            
        Returns:
            Optional[JobDescription]: Updated job if found
        """
        stmt = select(JobDescriptionModel).where(JobDescriptionModel.id == job_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.status = status
            await self.session.commit()
            await self.session.refresh(model)
            logger.info(f"Updated job {job_id} status to {status}")
            return self._job_to_domain(model)
        
        return None
    
    def _job_to_domain(self, model: JobDescriptionModel) -> JobDescription:
        """Convert ORM model to domain entity."""
        return JobDescription(
            id=model.id,
            user_id=model.user_id,
            raw_text=model.raw_text,
            company=model.company,
            role=model.role,
            status=model.status,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    def _analysis_to_domain(self, model: JobAnalysisModel) -> JobAnalysis:
        """Convert ORM model to domain entity."""
        return JobAnalysis(
            id=model.id,
            job_description_id=model.job_description_id,
            role=model.role,
            seniority_level=model.seniority_level,
            hard_skills=model.hard_skills or [],
            soft_skills=model.soft_skills or [],
            tools=model.tools or [],
            technologies=model.technologies or [],
            must_have=model.must_have or [],
            nice_to_have=model.nice_to_have or [],
            years_of_experience=model.years_of_experience,
            education_requirements=model.education_requirements or [],
            certifications=model.certifications or [],
            responsibilities=model.responsibilities or [],
            industry=model.industry,
            metadata=model.metadata or {},
            created_at=model.created_at,
        )
