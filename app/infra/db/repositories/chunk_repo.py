"""
Repository for Resume Chunks data access.
"""
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.resume import ResumeChunk
from app.infra.db.models.chunks import ResumeChunkModel
from app.core.logging import get_logger

logger = get_logger(__name__)


class ChunkRepository:
    """
    Repository for Resume Chunk entities.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create_chunk(self, chunk: ResumeChunk) -> ResumeChunk:
        """
        Create a new resume chunk.
        
        Args:
            chunk: ResumeChunk domain entity
            
        Returns:
            ResumeChunk: Created chunk
        """
        model = ResumeChunkModel(
            id=chunk.id,
            resume_id=chunk.resume_id,
            chunk_type=chunk.chunk_type,
            content=chunk.content,
            role=chunk.role,
            company=chunk.company,
            start_date=chunk.start_date,
            end_date=chunk.end_date,
            years_of_experience=chunk.years_of_experience,
            confidence_weight=chunk.confidence_weight,
            metadata=chunk.metadata,
            embedding=chunk.embedding,
        )
        
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        
        logger.info(f"Created chunk: {model.id}")
        return self._to_domain(model)
    
    async def create_chunks_batch(self, chunks: list[ResumeChunk]) -> list[ResumeChunk]:
        """
        Create multiple chunks in batch.
        
        Args:
            chunks: List of ResumeChunk entities
            
        Returns:
            list[ResumeChunk]: Created chunks
        """
        models = [
            ResumeChunkModel(
                id=chunk.id,
                resume_id=chunk.resume_id,
                chunk_type=chunk.chunk_type,
                content=chunk.content,
                role=chunk.role,
                company=chunk.company,
                start_date=chunk.start_date,
                end_date=chunk.end_date,
                years_of_experience=chunk.years_of_experience,
                confidence_weight=chunk.confidence_weight,
                metadata=chunk.metadata,
                embedding=chunk.embedding,
            )
            for chunk in chunks
        ]
        
        self.session.add_all(models)
        await self.session.commit()
        
        logger.info(f"Created {len(models)} chunks")
        return [self._to_domain(m) for m in models]
    
    async def get_chunks_by_resume_id(self, resume_id: str) -> list[ResumeChunk]:
        """
        Get all chunks for a resume.
        
        Args:
            resume_id: Resume ID
            
        Returns:
            list[ResumeChunk]: List of chunks
        """
        stmt = select(ResumeChunkModel).where(
            ResumeChunkModel.resume_id == resume_id
        ).order_by(ResumeChunkModel.created_at)
        
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        
        return [self._to_domain(m) for m in models]
    
    async def get_chunks_by_type(self, resume_id: str, chunk_type: str) -> list[ResumeChunk]:
        """
        Get chunks of specific type for a resume.
        
        Args:
            resume_id: Resume ID
            chunk_type: Type of chunk
            
        Returns:
            list[ResumeChunk]: List of matching chunks
        """
        stmt = select(ResumeChunkModel).where(
            (ResumeChunkModel.resume_id == resume_id) &
            (ResumeChunkModel.chunk_type == chunk_type)
        )
        
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        
        return [self._to_domain(m) for m in models]
    
    async def update_embedding(self, chunk_id: str, embedding: list[float]) -> Optional[ResumeChunk]:
        """
        Update chunk embedding.
        
        Args:
            chunk_id: Chunk ID
            embedding: Embedding vector
            
        Returns:
            Optional[ResumeChunk]: Updated chunk if found
        """
        stmt = select(ResumeChunkModel).where(ResumeChunkModel.id == chunk_id)
        result = await self.session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if model:
            model.embedding = embedding
            await self.session.commit()
            await self.session.refresh(model)
            logger.info(f"Updated embedding for chunk {chunk_id}")
            return self._to_domain(model)
        
        return None
    
    async def delete_chunks_by_resume_id(self, resume_id: str) -> int:
        """
        Delete all chunks for a resume.
        
        Args:
            resume_id: Resume ID
            
        Returns:
            int: Number of deleted chunks
        """
        stmt = select(ResumeChunkModel).where(ResumeChunkModel.resume_id == resume_id)
        result = await self.session.execute(stmt)
        models = result.scalars().all()
        count = len(models)
        
        for model in models:
            await self.session.delete(model)
        
        await self.session.commit()
        logger.info(f"Deleted {count} chunks for resume {resume_id}")
        
        return count
    
    def _to_domain(self, model: ResumeChunkModel) -> ResumeChunk:
        """Convert ORM model to domain entity."""
        return ResumeChunk(
            id=model.id,
            resume_id=model.resume_id,
            content=model.content,
            chunk_type=model.chunk_type,
            role=model.role,
            company=model.company,
            start_date=model.start_date,
            end_date=model.end_date,
            years_of_experience=model.years_of_experience,
            metadata=model.metadata,
            confidence_weight=model.confidence_weight,
            embedding=model.embedding,
            created_at=model.created_at,
        )
